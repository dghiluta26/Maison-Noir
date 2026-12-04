import { expect, test, type Page } from '@playwright/test'
import { aProduct, addToBag, ADMIN, fillAddress, register, signIn } from './store'

/** Nothing may be wider than a 360 px phone. */
async function expectFits(page: Page, path: string) {
  await page.goto(path)
  await page.waitForLoadState('networkidle')
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(wide, `${path} scrolls sideways`).toBeLessThanOrEqual(0)
}

test('visitor pages', async ({ page }) => {
  const product = await aProduct(page)
  for (const path of ['/', '/products', '/collections', `/products/${product.slug}`, '/cart', '/login', '/register', '/nothing-here']) {
    await expectFits(page, path)
  }
})

test('customer pages', async ({ page }) => {
  await register(page)
  await addToBag(page, await aProduct(page))
  await expectFits(page, '/cart')
  await expectFits(page, '/checkout')
  await fillAddress(page)
  for (const path of ['/checkout', '/account', '/account?tab=addresses', '/account?tab=favourites', '/account/orders', '/account/refunds']) {
    await expectFits(page, path)
  }
})

test('administration', async ({ page }) => {
  await signIn(page, ADMIN)
  for (const path of ['', '/orders', '/products', '/products/new', '/customers', '/discounts', '/discounts/new', '/reviews', '/categories', '/collections']) {
    await expectFits(page, `/admin${path}`)
  }
})
