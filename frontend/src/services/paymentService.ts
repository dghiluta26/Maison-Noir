/**
 * Payment service: the ONLY place the UI starts a payment and loads Stripe.js.
 *
 *   POST /api/payments/intent/   opens the payment of an own unpaid order
 *
 * The card is sent by Stripe's form directly to Stripe, never to our server. The
 * order becomes Paid only when Stripe confirms it to the server (webhook).
 */
import type { Stripe } from '@stripe/stripe-js'
import { loadStripe } from '@stripe/stripe-js/pure'
import { authRequest } from './authService'

const PUBLISHABLE_KEY = import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY ?? ''

let stripe: Promise<Stripe> | null = null

/** Loads Stripe.js once, when a payment is opened. Test keys only. */
export function getStripe(): Promise<Stripe> {
  stripe ??= load().catch((error: unknown) => {
    stripe = null // allow another try
    throw error
  })
  return stripe
}

async function load(): Promise<Stripe> {
  if (!PUBLISHABLE_KEY.startsWith('pk_test_')) throw new Error('Payments are not available at the moment.')
  // Without Stripe's floating test-mode badge, which covers part of the page.
  const options = { developerTools: { assistant: { enabled: false } } }
  const loaded = await loadStripe(PUBLISHABLE_KEY, options).catch(() => null)
  if (!loaded) throw new Error('The card form could not be loaded. Please check your connection and try again.')
  return loaded
}

/** Returns the client secret for Stripe's card form. Repeating it returns the same payment. */
export async function startPayment(orderNumber: string): Promise<string> {
  const data = await authRequest<{ client_secret: string }>('/payments/intent/', {
    method: 'POST',
    body: { order_number: orderNumber },
  })
  return data.client_secret
}
