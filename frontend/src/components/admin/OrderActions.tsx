import { useState } from 'react'
import { getAdminOrder, setOrderStatus } from '../../services/adminOrderService'
import { isUnauthorized } from '../../services/errors'
import type { AdminOrder, AdminOrderOutcome } from '../../types/admin'
import { formatPrice } from '../../utils/format'
import { isPayable } from '../../utils/orders'
import { FormAlert } from '../auth/AuthCard'
import { ConfirmDialog } from '../ui/ConfirmDialog'

const DONE: Record<AdminOrderOutcome, string> = {
  shipped: 'The order is marked as Shipped.',
  delivered: 'The order is marked as Delivered.',
  cancelled: 'The order was cancelled and its reserved stock released.',
  refunded: 'The order was refunded in full and cancelled. Its stock was restored.',
  refund_pending: 'The refund is still being processed by Stripe. The order is cancelled when it is confirmed.',
  unchanged: 'Nothing changed: the order already had this status.',
}

interface Action {
  status: 'shipped' | 'delivered' | 'cancelled'
  label: string
  question: string
  text: string
}

function availableActions(order: AdminOrder): Action[] {
  const actions: Action[] = []
  if (order.allowed_transitions.includes('shipped')) {
    actions.push({
      status: 'shipped',
      label: 'Mark as shipped',
      question: 'Mark this order as shipped?',
      text: 'The order can no longer be cancelled or refunded after this.',
    })
  }
  if (order.allowed_transitions.includes('delivered')) {
    actions.push({
      status: 'delivered',
      label: 'Mark as delivered',
      question: 'Mark this order as delivered?',
      text: 'This is the final status of the order.',
    })
  }
  if (order.allowed_transitions.includes('cancelled')) {
    actions.push(
      isPayable(order)
        ? {
            status: 'cancelled',
            label: 'Cancel order',
            question: 'Cancel this order?',
            text: 'The order is not paid. Its reserved stock is released. This cannot be undone.',
          }
        : {
            status: 'cancelled',
            label: 'Cancel and refund',
            question: 'Cancel and refund this order?',
            text: `${formatPrice(order.total)} is returned to the customer and the stock is restored. This cannot be undone.`,
          },
    )
  }
  if (order.can_retry_refund) {
    actions.push({
      status: 'cancelled',
      label: 'Check refund',
      question: 'Check the refund again?',
      text: 'Stripe is asked about the refund. It is sent again only if it was not made yet.',
    })
  }
  return actions
}

/** Status changes the server allows for this order, each with a confirmation. */
export function OrderActions({ order, onChange }: { order: AdminOrder; onChange: (order: AdminOrder) => void }) {
  const [action, setAction] = useState<Action | null>(null)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState('')
  const [error, setError] = useState('')
  const actions = availableActions(order)

  async function handleConfirm() {
    if (!action) return
    setBusy(true)
    setDone('')
    setError('')
    try {
      const result = await setOrderStatus(order.number, action.status)
      setDone(DONE[result.outcome])
      onChange(result.order)
    } catch (err) {
      // 401: <RequireAuth> redirects to the sign-in page.
      if (isUnauthorized(err)) return
      setError(err instanceof Error ? err.message : 'Something went wrong. Please try again.')
      // The order may have changed, for example the customer cancelled it meanwhile.
      await getAdminOrder(order.number).then(onChange, () => undefined)
    } finally {
      setBusy(false)
      setAction(null)
    }
  }

  return (
    <div className="space-y-4">
      {done && (
        <p role="status" className="border border-champagne bg-ivory px-4 py-3 text-sm">
          {done}
        </p>
      )}
      {error && <FormAlert>{error}</FormAlert>}

      {actions.length > 0 ? (
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
          {actions.map((item, index) => (
            <button
              key={item.label}
              type="button"
              className={index === 0 && item.status !== 'cancelled' ? 'btn-primary' : 'btn-outline'}
              onClick={() => setAction(item)}
            >
              {item.label}
            </button>
          ))}
        </div>
      ) : (
        <p className="text-sm text-espresso-soft">This order is in its final status.</p>
      )}

      {action && (
        <ConfirmDialog
          title={action.question}
          confirmLabel={action.label}
          busy={busy}
          onConfirm={() => void handleConfirm()}
          onClose={() => setAction(null)}
        >
          {action.text}
        </ConfirmDialog>
      )}
    </div>
  )
}
