import { useState } from 'react'
import { isUnauthorized } from '../../services/errors'
import { cancelOrder, getOrder, type CancelOutcome } from '../../services/orderService'
import type { Order } from '../../types/checkout'
import { formatPrice } from '../../utils/format'
import { isPayable } from '../../utils/orders'
import { FormAlert } from '../auth/AuthCard'

const SUCCESS: Record<CancelOutcome, string> = {
  cancelled: 'Your order was cancelled.',
  refunded: 'Your order was cancelled and the full amount was refunded.',
  refund_pending: 'Your refund was requested. The order is cancelled as soon as the refund is confirmed.',
  unchanged: 'This order was already cancelled.',
}

interface CancelOrderProps {
  order: Order
  onChange: (order: Order) => void
}

/** Cancels an order that was not shipped, after a confirmation; a paid one is refunded in full. */
export function CancelOrder({ order, onChange }: CancelOrderProps) {
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState('')
  const [error, setError] = useState('')
  const paid = !isPayable(order)

  async function handleCancel() {
    setBusy(true)
    setError('')
    try {
      const result = await cancelOrder(order.number)
      setDone(SUCCESS[result.outcome])
      onChange(result.order)
    } catch (err) {
      // 401: <RequireAuth> redirects to the sign-in page.
      if (isUnauthorized(err)) return
      setError(err instanceof Error ? err.message : 'Something went wrong. Please try again.')
      // The order may have changed, for example it was shipped meanwhile.
      await getOrder(order.number).then(onChange, () => undefined)
    } finally {
      setBusy(false)
      setConfirming(false)
    }
  }

  return (
    <div>
      {done && (
        <p role="status" className="border border-champagne bg-ivory px-4 py-3 text-sm">
          {done}
        </p>
      )}
      {error && <FormAlert>{error}</FormAlert>}

      {order.can_cancel && !confirming && (
        <button type="button" className="btn-outline w-full sm:w-auto" onClick={() => setConfirming(true)}>
          {paid ? 'Cancel and refund' : 'Cancel order'}
        </button>
      )}

      {order.can_cancel && confirming && (
        <section aria-labelledby="cancel-heading" className="border border-burgundy/40 bg-ivory p-5 sm:p-6">
          <h2 id="cancel-heading" className="text-2xl">
            Cancel this order?
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-espresso-soft">
            {paid
              ? `The whole order is cancelled and ${formatPrice(order.total)} is returned to your card. This cannot be undone.`
              : 'The order is cancelled and its products are released. This cannot be undone.'}
          </p>
          <div className="mt-5 flex flex-col gap-3 sm:flex-row">
            <button type="button" className="btn-primary" disabled={busy} onClick={() => void handleCancel()}>
              {busy ? 'Please wait…' : paid ? 'Yes, cancel and refund' : 'Yes, cancel order'}
            </button>
            <button type="button" className="btn-outline" disabled={busy} autoFocus onClick={() => setConfirming(false)}>
              Keep order
            </button>
          </div>
        </section>
      )}
    </div>
  )
}
