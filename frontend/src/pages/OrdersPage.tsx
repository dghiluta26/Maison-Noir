import { Link } from 'react-router'
import { OrderStatusBadge } from '../components/account/OrderParts'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useAsync } from '../hooks/useAsync'
import { useAuth } from '../hooks/useAuth'
import { isUnauthorized } from '../services/errors'
import { getOrders } from '../services/orderService'
import type { Order } from '../types/checkout'
import { formatPrice } from '../utils/format'
import { formatDate, isPayable } from '../utils/orders'

/** All orders of the customer, newest first (protected by <RequireAuth>). */
export function OrdersPage() {
  const { user } = useAuth()
  const orders = useAsync(() => getOrders(), [user?.id])

  // 401: <RequireAuth> redirects to the sign-in page.
  if (orders.status === 'error' && isUnauthorized(orders.error)) return null

  return (
    <div className="page-container py-8 sm:py-12">
      <title>My orders — MAISON NOIR</title>

      <nav aria-label="Breadcrumb" className="mb-8 text-xs text-espresso-soft">
        <ol className="flex flex-wrap items-center gap-2">
          <li>
            <Link to="/account" className="hover:text-burgundy">
              My account
            </Link>
          </li>
          <li aria-hidden="true">/</li>
          <li aria-current="page" className="text-espresso">
            Orders
          </li>
        </ol>
      </nav>

      <div className="flex flex-wrap items-baseline justify-between gap-x-8 gap-y-3">
        <h1 className="text-4xl sm:text-5xl">My orders</h1>
        <Link to="/account/refunds" className="py-1 text-xs font-semibold tracking-[0.18em] text-burgundy uppercase hover:underline">
          View refunds
        </Link>
      </div>

      <div className="mt-10">
        {orders.status === 'loading' && (
          <div role="status" aria-label="Loading orders" className="space-y-4">
            {[0, 1, 2].map((i) => (
              <div key={i} className="h-28 animate-pulse border border-line bg-ivory-deep/40" />
            ))}
          </div>
        )}

        {orders.status === 'error' && (
          <StatusMessage
            role="alert"
            title="We couldn't load your orders"
            action={
              <button type="button" className="btn-outline" onClick={orders.retry}>
                Try again
              </button>
            }
          >
            Please check your connection and try again.
          </StatusMessage>
        )}

        {orders.status === 'success' &&
          (orders.data.length === 0 ? (
            <StatusMessage
              title="No orders yet"
              action={
                <Link to="/products" className="btn-primary">
                  Discover the collections
                </Link>
              }
            >
              Your orders will appear here once you have placed one.
            </StatusMessage>
          ) : (
            <ul className="space-y-4">
              {orders.data.map((order) => (
                <li key={order.number}>
                  <OrderRow order={order} />
                </li>
              ))}
            </ul>
          ))}
      </div>
    </div>
  )
}

function OrderRow({ order }: { order: Order }) {
  const itemCount = order.items.reduce((sum, item) => sum + item.quantity, 0)
  return (
    <article className="flex flex-col gap-5 border border-line bg-ivory p-5 sm:p-6 md:flex-row md:items-center md:gap-8">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <h2 className="text-xl break-words">{order.number}</h2>
          <OrderStatusBadge order={order} />
        </div>
        <p className="mt-2 text-sm text-espresso-soft">Placed on {formatDate(order.created_at)}</p>
        <p className="mt-1 text-sm break-words text-espresso-soft">
          {order.items.map((item) => `${item.quantity} × ${item.product_name}`).join(', ')}
        </p>
      </div>

      <p className="flex items-baseline justify-between gap-4 text-sm md:block md:text-right">
        <span className="text-espresso-soft">
          {itemCount} {itemCount === 1 ? 'item' : 'items'}
        </span>
        <span className="font-semibold md:mt-1 md:block">{formatPrice(order.total)}</span>
      </p>

      <div className="flex flex-col gap-3 sm:flex-row md:flex-col lg:flex-row">
        {isPayable(order) && (
          <Link to={`/checkout/payment/${order.number}`} className="btn-primary" aria-label={`Pay order ${order.number}`}>
            Pay now
          </Link>
        )}
        <Link to={`/account/orders/${order.number}`} className="btn-outline" aria-label={`Details of order ${order.number}`}>
          Order details
        </Link>
      </div>
    </article>
  )
}
