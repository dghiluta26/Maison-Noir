import { expect, test } from '@playwright/test'
import { aProduct, addToBag, API, fillAddress, placeOrder, register, sendPaid, shownTotal, stubStripe } from './store'

test('a visitor fills a bag, creates an account and pays', async ({ page }) => {
  const stripe = await stubStripe(page)
  const product = await aProduct(page)

  await addToBag(page, product)
  await page.goto('/cart')
  await page.getByRole('link', { name: 'Proceed to checkout' }).click()
  await expect(page).toHaveURL(/login/)
  await page.getByRole('main').getByRole('link', { name: /create/i }).click()
  await register(page)

  // The bag followed the customer, and so did the page they wanted.
  await expect(page.getByRole('heading', { name: 'Checkout' })).toBeVisible()
  await fillAddress(page)
  const number = await placeOrder(page)
  const amount = await shownTotal(page)
  await page.getByRole('button', { name: /^Pay / }).click()

  // The browser said "paid"; the order is not, until Stripe's own event arrives.
  await expect(page).toHaveURL(new RegExp(`confirmation/${number}`))
  await expect(page.getByText('waiting for the payment confirmation')).toBeVisible()
  expect((await sendPaid(page, stripe.intents[0], amount, { secret: 'whsec_wrong' })).status()).toBe(400)
  await page.reload()
  await expect(page.getByText('waiting for the payment confirmation')).toBeVisible()

  expect((await sendPaid(page, stripe.intents[0], amount, { id: `evt_${number}` })).status()).toBe(200)
  await expect(page.getByText('Your payment is confirmed')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Shopping bag, 0 items' })).toBeAttached()

  const stock = async () => (await (await page.request.get(`${API}/products/${product.slug}/`)).json()).stock_quantity
  expect(await stock()).toBe(product.stock_quantity - 1)
  expect((await sendPaid(page, stripe.intents[0], amount, { id: `evt_${number}` })).status()).toBe(200)
  expect(await stock()).toBe(product.stock_quantity - 1)

  await page.goto('/account/orders')
  await page.getByRole('link', { name: `Details of order ${number}` }).click()
  await expect(page.getByRole('main').getByText(product.name).first()).toBeVisible()
})

test('a declined card can be tried again on the same order', async ({ page }) => {
  const stripe = await stubStripe(page, ['declined', 'succeeded'])
  await register(page)
  await addToBag(page, await aProduct(page))
  await page.goto('/checkout')
  await fillAddress(page)
  const number = await placeOrder(page)
  const amount = await shownTotal(page)

  await page.getByRole('button', { name: /^Pay / }).click()
  await expect(page.getByText('Your card was declined.')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Shopping bag, 1 item', exact: true })).toBeAttached()

  await page.getByRole('button', { name: /^Pay / }).click()
  await expect(page).toHaveURL(new RegExp(`confirmation/${number}`))
  expect(new Set(stripe.intents).size).toBe(1)
  expect((await sendPaid(page, stripe.intents[0], amount)).status()).toBe(200)
  await expect(page.getByText('Your payment is confirmed')).toBeVisible()
})
