import { useState, type FormEvent } from 'react'
import { Elements, PaymentElement, useElements, useStripe } from '@stripe/react-stripe-js'
import type { Appearance } from '@stripe/stripe-js'
import { useAsync } from '../../hooks/useAsync'
import { isUnauthorized } from '../../services/errors'
import { getStripe, startPayment } from '../../services/paymentService'
import type { Order } from '../../types/checkout'
import { formatPrice } from '../../utils/format'
import { FormAlert } from '../auth/AuthCard'

interface PaymentFormProps {
  order: Order
  /** Stripe accepted the card. The order is Paid only after the webhook. */
  onSubmitted: () => void
}

/** Payment step: opens the order's payment and shows Stripe's card form. */
export function PaymentForm({ order, onSubmitted }: PaymentFormProps) {
  const payment = useAsync(() => Promise.all([getStripe(), startPayment(order.number)]), [order.number])

  if (payment.status === 'loading') {
    return (
      <p role="status" className="text-sm text-espresso-soft">
        Opening the secure payment…
      </p>
    )
  }
  if (payment.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(payment.error)) return null
    return (
      <>
        <FormAlert>{payment.error.message}</FormAlert>
        <button type="button" className="btn-outline" onClick={payment.retry}>
          Try again
        </button>
      </>
    )
  }

  const [stripe, clientSecret] = payment.data
  return (
    <Elements key={clientSecret} stripe={stripe} options={{ clientSecret, appearance: brandAppearance(), locale: 'en' }}>
      <CardForm order={order} onSubmitted={onSubmitted} onReload={payment.retry} />
    </Elements>
  )
}

function CardForm({ order, onSubmitted, onReload }: PaymentFormProps & { onReload: () => void }) {
  const stripe = useStripe()
  const elements = useElements()
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(false)
  const [paying, setPaying] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!stripe || !elements || paying) return
    setPaying(true)
    setError(null)
    try {
      const result = await stripe.confirmPayment({
        elements,
        // Used only if the bank needs to open its own page.
        confirmParams: { return_url: `${window.location.origin}/checkout/confirmation/${order.number}` },
        redirect: 'if_required',
      })
      if (!result.error) {
        const { status } = result.paymentIntent
        if (status === 'succeeded' || status === 'processing') {
          onSubmitted()
          return
        }
        setError('The payment was not completed. Please try again.')
      } else if (
        result.error.type === 'card_error' ||
        result.error.type === 'validation_error' ||
        result.error.code === 'payment_intent_authentication_failure'
      ) {
        // Declined card, incomplete form or failed bank check: the same payment can be tried again.
        setError(result.error.message ?? 'Your card was not accepted. Please try another card.')
      } else {
        // The result is unknown or the payment was closed: ask the server for its current state.
        setError('We could not confirm the payment. Please reload it before trying again.')
        setFailed(true)
      }
    } catch {
      setError('We could not confirm the payment. Please reload it before trying again.')
      setFailed(true)
    }
    setPaying(false)
  }

  return (
    <form onSubmit={(event) => void handleSubmit(event)}>
      {error && <FormAlert>{error}</FormAlert>}
      <PaymentElement
        options={{ layout: 'tabs', wallets: { applePay: 'never', googlePay: 'never', link: 'never' } }}
        onReady={() => setReady(true)}
        onLoadError={() => {
          setError('The card form could not be loaded. Please try again.')
          setFailed(true)
        }}
      />
      {failed ? (
        <button type="button" className="btn-outline mt-6 w-full" onClick={onReload}>
          Reload payment
        </button>
      ) : (
        <button type="submit" className="btn-primary mt-6 w-full" disabled={!ready || paying}>
          {paying ? 'Processing…' : `Pay ${formatPrice(order.total)}`}
        </button>
      )}
      <p className="mt-3 text-xs text-espresso-soft">
        Payments are processed securely by Stripe in test mode. Use a test card, never a real one.
      </p>
    </form>
  )
}

/** Stripe's form lives in its own frame, so it gets the brand colours from the design tokens. */
function brandAppearance(): Appearance {
  const styles = getComputedStyle(document.documentElement)
  const token = (name: string) => styles.getPropertyValue(name).trim()
  return {
    theme: 'stripe',
    variables: {
      colorPrimary: token('--color-burgundy'),
      colorBackground: token('--color-ivory'),
      colorText: token('--color-espresso'),
      colorDanger: token('--color-burgundy'),
      borderRadius: '0px',
      fontFamily: 'system-ui, sans-serif',
    },
    rules: {
      '.Input': { borderColor: token('--color-taupe'), boxShadow: 'none' },
    },
  }
}
