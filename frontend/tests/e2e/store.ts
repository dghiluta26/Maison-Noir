import { createHmac } from 'node:crypto'
import { expect, type Page } from '@playwright/test'

export const API = 'http://localhost:8001/api'
export const PASSWORD = 'Parfum-de-nuit-26'
export const ADMIN = 'admin@shop.example'
const WEBHOOK_SECRET = 'whsec_e2e' // the secret of config.settings.e2e, used nowhere else

let customers = 0

/** A name is never used twice, not even by two test runs on the same server. */
export const unique = (name: string) => `${name}${Date.now().toString(36)}${++customers}`

export interface Product {
  id: number
  slug: string
  name: string
  price: string
  stock_quantity: number
}

/** The first product with enough stock; `skip` gives each test its own. */
export async function aProduct(page: Page, skip = 0): Promise<Product> {
  const response = await page.request.get(`${API}/products/?availability=in_stock&ordering=-price`)
  const products: Product[] = (await response.json()).results
  return products.filter((product) => product.stock_quantity >= 4)[skip]
}

export async function addToBag(page: Page, product: Product) {
  await page.goto(`/products/${product.slug}`)
  await page.getByRole('button', { name: 'Add to bag' }).click()
  await expect(page.getByRole('link', { name: /Shopping bag, [1-9]/ })).toBeAttached()
}

/** Creates an account with the form that is open, or opens it. */
export async function register(page: Page) {
  if (new URL(page.url()).pathname !== '/register') await page.goto('/register')
  const email = `${unique('ana')}@shop.example`
  await page.getByLabel('First name').fill('Ana')
  await page.getByLabel('Last name').fill('Pop')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByLabel('Confirm password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).not.toHaveURL(/register/)
  return email
}

export async function signIn(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByRole('main').getByRole('button', { name: 'Sign in' }).click()
  await expect(page).not.toHaveURL(/login/)
}

export async function fillAddress(page: Page) {
  await page.getByLabel('Full name').fill('Ana Pop')
  await page.getByLabel('Phone').fill('0712345678')
  await page.getByLabel('Street and number').fill('Str. Unirii 10')
  await page.getByLabel('City').fill('Craiova')
  await page.getByLabel('County').fill('Dolj')
  await page.getByLabel('Postal code').fill('200585')
  await page.getByRole('button', { name: 'Save and use this address' }).click()
}

/** From the checkout page to the open card form. Returns the number of the order. */
export async function placeOrder(page: Page) {
  await page.getByRole('button', { name: 'Continue to payment' }).click()
  await expect(page.getByRole('button', { name: /^Pay / })).toBeEnabled()
  return (await page.locator('#order-heading').innerText()).trim()
}

/**
 * Stands in for Stripe.js. The card form asks nobody: a test chooses the answers of
 * the bank, in order. The server still marks an order Paid only after a signed event.
 */
export async function stubStripe(page: Page, answers: ('declined' | 'succeeded')[] = ['succeeded']) {
  const intents: string[] = []
  await page.exposeFunction('e2ePay', (clientSecret: string) => {
    intents.push(clientSecret.split('_secret_')[0])
    return answers.shift() ?? 'succeeded'
  })
  await page.route('https://js.stripe.com/**', (route) =>
    route.fulfill({ contentType: 'text/javascript', body: `(${stripeJs.toString()})()` }),
  )
  return { intents }
}

function stripeJs() {
  const element = () => {
    const listeners: Record<string, () => void> = {}
    const self = {
      on: (event: string, listener: () => void) => {
        listeners[event] = listener
        return self
      },
      off: () => self,
      mount: (node: HTMLElement) => {
        node.textContent = 'Card form'
        setTimeout(() => listeners.ready?.())
      },
      update: () => undefined,
      destroy: () => undefined,
    }
    return self
  }
  const Stripe = () => {
    let secret = ''
    return {
      _registerWrapper: () => undefined,
      registerAppInfo: () => undefined,
      createToken: () => undefined,
      createPaymentMethod: () => undefined,
      confirmCardPayment: () => undefined,
      elements: (options: { clientSecret: string }) => {
        secret = options.clientSecret
        return { create: element, getElement: () => null, update: () => undefined, on: () => undefined }
      },
      confirmPayment: async () => {
        const answer = await (window as unknown as { e2ePay: (secret: string) => Promise<string> }).e2ePay(secret)
        return answer === 'declined'
          ? { error: { type: 'card_error', code: 'card_declined', message: 'Your card was declined.' } }
          : { paymentIntent: { status: 'succeeded' } }
      },
    }
  }
  Object.assign(window, { Stripe: Object.assign(Stripe, { version: 'endive' }) })
}

/** The event that Stripe sends after a payment, signed like Stripe signs it. */
export async function sendPaid(page: Page, intent: string, amount: number, { secret = WEBHOOK_SECRET, id = unique('evt_') } = {}) {
  const created = Math.floor(Date.now() / 1000)
  const body = JSON.stringify({
    id,
    object: 'event',
    type: 'payment_intent.succeeded',
    livemode: false,
    created,
    data: {
      object: { id: intent, object: 'payment_intent', status: 'succeeded', amount, amount_received: amount, currency: 'ron', metadata: {} },
    },
  })
  const signature = createHmac('sha256', secret).update(`${created}.${body}`).digest('hex')
  return page.request.post(`${API}/payments/webhook/`, {
    data: Buffer.from(body),
    headers: { 'Content-Type': 'application/json', 'Stripe-Signature': `t=${created},v1=${signature}` },
  })
}

/** The total on the page, in bani. */
export async function shownTotal(page: Page) {
  const text = await page.locator('dt:text-is("Total") + dd').innerText()
  const [lei, bani = '00'] = text.replace(/[^\d.,]/g, '').split(/[.,](?=\d{2}$)/)
  return Number(lei.replace(/\D/g, '')) * 100 + Number(bani)
}

/** A new customer with a paid order. */
export async function buy(page: Page, product: Product) {
  const stripe = await stubStripe(page)
  const email = await register(page)
  await addToBag(page, product)
  await page.goto('/checkout')
  await fillAddress(page)
  const number = await placeOrder(page)
  const amount = await shownTotal(page)
  await page.getByRole('button', { name: /^Pay / }).click()
  await expect(page).toHaveURL(new RegExp(`confirmation/${number}`))
  expect((await sendPaid(page, stripe.intents[0], amount)).status()).toBe(200)
  await expect(page.getByText('Your payment is confirmed')).toBeVisible()
  return { email, number }
}
