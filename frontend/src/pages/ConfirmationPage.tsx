import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { SummaryLine, TotalsList } from '../components/checkout/CheckoutParts'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useCart } from '../hooks/useCart'
import { isNotFound, isUnauthorized } from '../services/errors'
import { getOrder } from '../services/orderService'
import type { Order } from '../types/checkout'
import { NotFoundPage } from './NotFoundPage'

/** How often, and how many times, the order is checked while its payment is being confirmed. */
const CHECK_EVERY_MS = 3000
const MAX_CHECKS = 20

/**
 * Order confirmation (protected by <RequireAuth>). Being on this page never makes an
 * order Paid: it only shows the state the server received from Stripe's webhook.
 */
export function ConfirmationPage() {
  const { number = '' } = useParams()
  return <Confirmation key={number} number={number} />
}

function Confirmation({ number }: { number: string }) {
  const [searchParams] = useSearchParams()
  const { reload } = useCart()
  const [order, setOrder] = useState<Order | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const [waiting, setWaiting] = useState(true)
  const [attempt, setAttempt] = useState(0)
  // Added by Stripe when the bank opened its own page and refused the payment.
  const refused = searchParams.get('redirect_status') === 'failed'

  function handleRetry() {
    setWaiting(true)
    setAttempt((n) => n + 1)
  }

  useEffect(() => {
    let active = true
    let timer: number | undefined
    let checks = 0

    async function check() {
      checks += 1
      try {
        const current = await getOrder(number)
        if (!active) return
        setOrder(current)
        setError(null)
        if (current.payment_status !== 'unpaid' || current.status !== 'new') {
          setWaiting(false)
          reload() // the server removes the purchased products from the bag
          return
        }
      } catch (err) {
        if (!active) return
        setError(err instanceof Error ? err : new Error(String(err)))
        if (isNotFound(err) || isUnauthorized(err)) return
      }
      if (refused || checks >= MAX_CHECKS) setWaiting(false)
      else timer = window.setTimeout(() => void check(), CHECK_EVERY_MS)
    }

    void check()
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [number, attempt, refused, reload])

  if (!order) {
    if (error) {
      // 401: <RequireAuth> redirects to the sign-in page.
      if (isUnauthorized(error)) return null
      if (isNotFound(error)) return <NotFoundPage />
      if (!waiting) {
        return (
          <div className="page-container">
            <StatusMessage
              role="alert"
              title="We couldn't load your order"
              action={
                <button type="button" className="btn-outline" onClick={handleRetry}>
                  Try again
                </button>
              }
            >
              Please check your connection and try again.
            </StatusMessage>
          </div>
        )
      }
    }
    return (
      <p role="status" className="page-container py-20 text-center text-sm text-espresso-soft">
        Loading your order…
      </p>
    )
  }

  const unpaid = order.status === 'new' && order.payment_status === 'unpaid'
  const { title, text } = message(order, unpaid, refused, waiting)

  return (
    <div className="page-container py-12 sm:py-16">
      <title>Order confirmation — MAISON NOIR</title>

      <div className="mx-auto max-w-2xl">
        <header role="status" className="text-center">
          <p className="eyebrow">Order {order.number}</p>
          <h1 className="mt-3 text-4xl sm:text-5xl">{title}</h1>
          <p className="mt-4 text-sm leading-relaxed text-espresso-soft">{text}</p>
        </header>

        <section aria-labelledby="summary-heading" className="mt-10 border border-line bg-ivory p-6 sm:p-8">
          <h2 id="summary-heading" className="text-2xl">
            Order summary
          </h2>
          <ul className="mt-6 space-y-3 border-b border-line pb-6 text-sm">
            {order.items.map((item) => (
              <SummaryLine key={item.id} label={`${item.quantity} × ${item.product_name}`} total={item.line_total} />
            ))}
          </ul>
          <TotalsList totals={order} deliveryName={order.delivery_method_name} />
        </section>

        <div className="mt-8 flex flex-wrap justify-center gap-4">
          {unpaid && (refused || !waiting) && (
            <Link to={`/checkout/payment/${order.number}`} className={refused ? 'btn-primary' : 'btn-outline'}>
              {refused ? 'Try the payment again' : 'Open payment'}
            </Link>
          )}
          <Link to="/account?tab=orders" className={refused ? 'btn-outline' : 'btn-primary'}>
            View my orders
          </Link>
        </div>
      </div>
    </div>
  )
}

function message(order: Order, unpaid: boolean, refused: boolean, waiting: boolean): { title: string; text: string } {
  if (order.status === 'cancelled') {
    return { title: 'Order cancelled', text: 'This order was cancelled. If your payment was taken, it is refunded automatically.' }
  }
  if (!unpaid) {
    return { title: 'Thank you', text: 'Your payment is confirmed and your order is being prepared.' }
  }
  if (refused) {
    return { title: 'Payment not completed', text: 'Your bank did not approve the payment. Your order is saved and your bag was kept.' }
  }
  if (waiting) {
    return { title: 'Thank you', text: 'We received your order and are waiting for the payment confirmation.' }
  }
  return {
    title: 'Awaiting confirmation',
    text: 'Your order is saved. The payment has not been confirmed yet; you can follow it in your orders.',
  }
}
