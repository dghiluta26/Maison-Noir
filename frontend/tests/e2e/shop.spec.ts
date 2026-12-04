import { expect, test } from '@playwright/test'
import { aProduct, addToBag } from './store'

test('search finds a product and keeps the search in the address', async ({ page }) => {
  const product = await aProduct(page)
  await page.goto('/products')
  await page.locator('#catalogue-search').fill(product.name)
  await page.locator('#catalogue-search').press('Enter')
  await expect(page).toHaveURL(/search=/)
  await expect(page.getByRole('heading', { level: 1 })).toContainText(product.name)
  await expect(page.getByRole('main').getByRole('link', { name: product.name }).first()).toBeVisible()

  await page.reload()
  await expect(page.getByRole('heading', { level: 1 })).toContainText(product.name)
  await page.getByRole('main').getByRole('link', { name: product.name }).first().click()
  await expect(page.getByRole('heading', { level: 1, name: product.name })).toBeVisible()
  await page.goBack()
  await expect(page).toHaveURL(/search=/)
})

test('a search without results says so', async ({ page }) => {
  await page.goto('/products?search=nothing-like-this')
  await expect(page.getByText('No products found')).toBeVisible()
})

test('filters and sorting work together from a shared link', async ({ page }) => {
  await page.goto('/products?ordering=price&availability=in_stock')
  await expect(page.getByRole('main').locator('a[href^="/products/"]').first()).toBeVisible()
  await page.reload()
  await expect(page).toHaveURL(/ordering=price/)
  await expect(page).toHaveURL(/availability=in_stock/)
  await expect(page.locator('select[name="ordering"]')).toHaveValue('price')
})

test('an unknown page and an unknown product are not found', async ({ page }) => {
  for (const path of ['/nothing-here', '/products/nothing-here']) {
    await page.goto(path)
    await expect(page.getByText(/^(Page|Product) not found/)).toBeVisible()
  }
})

test('the bag of a visitor survives a reload', async ({ page }) => {
  await addToBag(page, await aProduct(page))
  await page.goto('/cart')
  await page.reload()
  await expect(page.getByLabel(/^Quantity of/)).toHaveValue('1')
  await page.getByRole('button', { name: /^Remove/ }).click()
  await expect(page.getByText(/your bag is empty/i)).toBeVisible()
})
