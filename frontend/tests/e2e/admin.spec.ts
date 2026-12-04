import { expect, test } from '@playwright/test'
import { ADMIN, aProduct, addToBag, buy, fillAddress, register, shownTotal, signIn, unique } from './store'

test('a customer is denied, on the page and by the server', async ({ page }) => {
  await register(page)
  const answer = page.waitForResponse((response) => response.url().includes('/auth/refresh/') && response.ok())
  await page.goto('/admin')
  await expect(page.getByText('Access denied')).toBeVisible()
  const { access } = await (await answer).json()
  const response = await page.request.get('http://localhost:8001/api/admin/orders/', {
    headers: { Authorization: `Bearer ${access}` },
  })
  expect(response.status()).toBe(403)
})

test('an order is shipped and delivered, then reviewed; a hidden review disappears', async ({ browser, page }) => {
  const product = await aProduct(page, 1)
  const { number } = await buy(page, product)
  const office = await (await browser.newContext()).newPage()
  await signIn(office, ADMIN)

  await office.goto(`/admin/orders/${number}`)
  for (const label of ['Mark as shipped', 'Mark as delivered']) {
    await office.getByRole('button', { name: label }).click()
    await office.getByRole('dialog').getByRole('button', { name: label }).click()
    await expect(office.getByRole('dialog')).toBeHidden()
    await expect(office.getByRole('button', { name: label })).toHaveCount(0)
  }
  await page.goto(`/account/orders/${number}`)
  await expect(page.getByText('Delivered').first()).toBeVisible()

  const comment = unique('A quiet smoke ')
  await page.goto(`/products/${product.slug}`)
  await page.getByText(/^4 stars/).locator('..').click()
  await page.getByLabel(/Your review/).fill(comment)
  await page.getByRole('button', { name: 'Publish review' }).click()
  await expect(page.getByText(/Thank you for your review/)).toBeVisible()

  const visitor = await (await browser.newContext()).newPage()
  await visitor.goto(`/products/${product.slug}`)
  await expect(visitor.getByText(comment)).toBeVisible()
  await office.goto('/admin/reviews')
  await office.getByRole('listitem').filter({ hasText: comment }).getByRole('button', { name: /^Hide/ }).click()
  await expect(office.getByRole('button', { name: /^Show the review/ })).toBeVisible()
  await visitor.reload()
  await expect(visitor.getByRole('heading', { level: 1, name: product.name })).toBeVisible()
  await expect(visitor.getByText(comment)).toHaveCount(0)
  await office.context().close()
  await visitor.context().close()
})

test('a paid order is cancelled and refunded', async ({ browser, page }) => {
  const { number } = await buy(page, await aProduct(page, 2))
  const office = await (await browser.newContext()).newPage()
  await signIn(office, ADMIN)
  await office.goto(`/admin/orders/${number}`)
  await office.getByRole('button', { name: 'Cancel and refund' }).click()
  await office.getByRole('dialog').getByRole('button', { name: 'Cancel and refund' }).click()
  await expect(office.getByRole('button', { name: 'Cancel and refund' })).toHaveCount(0)
  await page.goto(`/account/orders/${number}`)
  await expect(page.getByText(/refunded/i).first()).toBeVisible()
  await office.context().close()
})

test('a discount code made by the administrator lowers the total', async ({ browser, page }) => {
  const code = unique('E2E').toUpperCase()
  const office = await (await browser.newContext()).newPage()
  await signIn(office, ADMIN)
  await office.goto('/admin/discounts/new')
  await office.getByLabel('Code', { exact: true }).fill(code)
  await office.getByLabel('Value, in %').fill('10')
  await office.getByLabel('Valid until').fill('2099-01-01T10:00')
  await office.getByLabel('Maximum uses').fill('5')
  await office.getByRole('button', { name: 'Add discount code' }).click()
  await expect(office).not.toHaveURL(/new$/)
  await office.context().close()

  const product = await aProduct(page, 3)
  await register(page)
  await addToBag(page, product)
  await page.goto('/checkout')
  await fillAddress(page)
  const before = await shownTotal(page)
  await page.getByLabel('Discount code').fill(code.toLowerCase())
  await page.getByRole('button', { name: 'Apply' }).click()
  await expect(page.getByText(`Discount (${code})`)).toBeVisible()
  expect(await shownTotal(page)).toBeLessThan(before)
})
