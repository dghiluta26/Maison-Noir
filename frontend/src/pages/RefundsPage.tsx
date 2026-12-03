import { Link } from 'react-router'
import { RefundInfo } from '../components/account/OrderParts'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useAsync } from '../hooks/useAsync'
import { useAuth } from '../hooks/useAuth'
import { isUnauthorized } from '../services/errors'
import { getOrders } from '../services/orderService'
import { customerRefunds, formatDate, type CustomerRefund } from '../utils/orders'

/** Refunds of the customer's orders (protected by <RequireAuth>). Read-only: they start on the order page. */
export function RefundsPage() {
  const { user } = useAuth()
  const orders = useAsync(() => getOrders(), [user?.id])

  // 401: <RequireAuth> redirects to the sign-in page.
  if (orders.status === 'error' && isUnauthorized(orders.error)) return null

  return (
    <div className="page-container py-8 sm:py-12">
      <title>My refunds — MAISON NOIR</title>

      <nav aria-label="Breadcrumb" className="mb-8 text-xs text-espresso-soft">
        <ol className="flex flex-wrap items-center gap-2">
          <li>
            <Link to="/account" className="hover:text-burgundy">
              My account
            </Link>
          </li>
          <li aria-hidden="true">/</li>
          <li aria-current="page" className="text-espresso">
            Refunds
          </li>
        </ol>
      </nav>

      <h1 className="text-4xl sm:text-5xl">My refunds</h1>
      <p className="mt-4 max-w-2xl text-sm leading-relaxed text-espresso-soft">
        A paid order can be cancelled from its details page until it is shipped. The full amount is returned to your card.
      </p>

      <div className="mt-10">
        {orders.status === 'loading' && (
          <div role="status" aria-label="Loading refunds" className="space-y-4">
            {[0, 1].map((i) => (
              <div key={i} className="h-28 animate-pulse border border-line bg-ivory-deep/40" />
            ))}
          </div>
        )}

        {orders.status === 'error' && (
          <StatusMessage
            role="alert"
            title="We couldn't load your refunds"
            action={
              <button type="button" className="btn-outline" onClick={orders.retry}>
                Try again
              </button>
            }
          >
            Please check your connection and try again.
          </StatusMessage>
        )}

        {orders.status === 'success' && <RefundList refunds={customerRefunds(orders.data)} />}
      </div>
    </div>
  )
}

function RefundList({ refunds }: { refunds: CustomerRefund[] }) {
  if (refunds.length === 0) {
    return (
      <StatusMessage
        title="No refunds"
        action={
          <Link to="/account/orders" className="btn-primary">
            View my orders
          </Link>
        }
      >
        The refunds of your orders will appear here.
      </StatusMessage>
    )
  }

  return (
    <ul className="space-y-4">
      {refunds.map(({ order, refund }) => (
        <li key={refund.id}>
          <article className="flex flex-col gap-5 border border-line bg-ivory p-5 sm:p-6 md:flex-row md:items-center md:gap-8">
            <div className="min-w-0 md:w-64 md:shrink-0">
              <h2 className="text-xl break-words">{order.number}</h2>
              {refund.paid_at && <p className="mt-2 text-sm text-espresso-soft">Paid on {formatDate(refund.paid_at)}</p>}
            </div>
            <div className="min-w-0 flex-1">
              <RefundInfo refund={refund} />
            </div>
            <Link to={`/account/orders/${order.number}`} className="btn-outline" aria-label={`Details of order ${order.number}`}>
              Order details
            </Link>
          </article>
        </li>
      ))}
    </ul>
  )
}
