import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import { CancelOrder } from '../components/account/CancelOrder'
import { OrderAddress, OrderItemList, OrderStatusBadge, OrderTimeline, RefundInfo } from '../components/account/OrderParts'
import { TotalsList } from '../components/checkout/CheckoutParts'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useAsync } from '../hooks/useAsync'
import { isNotFound, isUnauthorized } from '../services/errors'
import { getOrder } from '../services/orderService'
import type { Order } from '../types/checkout'
import { formatDate, isPayable } from '../utils/orders'

/** One order of the customer (protected by <RequireAuth>). */
export function OrderDetailPage() {
  const { number = '' } = useParams()
  const order = useAsync(() => getOrder(number), [number])

  if (order.status === 'loading') {
    return (
      <p role="status" className="page-container py-20 text-center text-sm text-espresso-soft">
        Loading your order…
      </p>
    )
  }

  if (order.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(order.error)) return null
    return (
      <div className="page-container">
        {isNotFound(order.error) ? (
          <>
            <title>Order not found — MAISON NOIR</title>
            <StatusMessage
              title="Order not found"
              action={
                <Link to="/account?tab=orders" className="btn-primary">
                  View my orders
                </Link>
              }
            >
              There is no order with this number in your account.
            </StatusMessage>
          </>
        ) : (
          <StatusMessage
            role="alert"
            title="We couldn't load your order"
            action={
              <button type="button" className="btn-outline" onClick={order.retry}>
                Try again
              </button>
            }
          >
            Please check your connection and try again.
          </StatusMessage>
        )}
      </div>
    )
  }

  return <OrderDetail key={order.data.number} loaded={order.data} />
}

function OrderDetail({ loaded }: { loaded: Order }) {
  // Replaced when the customer cancels the order.
  const [order, setOrder] = useState(loaded)

  return (
    <div className="page-container py-8 sm:py-12">
      <title>{`Order ${order.number} — MAISON NOIR`}</title>

      <nav aria-label="Breadcrumb" className="mb-8 text-xs text-espresso-soft">
        <ol className="flex flex-wrap items-center gap-2">
          <li>
            <Link to="/account" className="hover:text-burgundy">
              My account
            </Link>
          </li>
          <li aria-hidden="true">/</li>
          <li>
            <Link to="/account?tab=orders" className="hover:text-burgundy">
              Order history
            </Link>
          </li>
          <li aria-hidden="true">/</li>
          <li aria-current="page" className="text-espresso">
            {order.number}
          </li>
        </ol>
      </nav>

      <header className="flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
        <div className="min-w-0">
          <p className="eyebrow">Order</p>
          <h1 className="mt-2 text-3xl break-words sm:text-5xl">{order.number}</h1>
          <p className="mt-3 flex flex-wrap items-center gap-3 text-sm text-espresso-soft">
            Placed on {formatDate(order.created_at)} <OrderStatusBadge order={order} />
          </p>
        </div>
        {isPayable(order) && (
          <Link to={`/checkout/payment/${order.number}`} className="btn-primary w-full sm:w-auto">
            Pay now
          </Link>
        )}
      </header>

      <div className="mt-8">
        <CancelOrder order={order} onChange={setOrder} />
      </div>

      <div className="mt-10">
        <OrderTimeline order={order} />
      </div>

      <div className="mt-12 grid items-start gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Panel id="products" title="Products">
          <OrderItemList order={order} />
        </Panel>

        <div className="space-y-8">
          {order.refunds.length > 0 && (
            <Panel id="refund" title="Refund">
              <div className="space-y-5">
                {order.refunds.map((refund) => (
                  <RefundInfo key={refund.id} refund={refund} />
                ))}
              </div>
            </Panel>
          )}
          <Panel id="summary" title="Summary">
            <TotalsList totals={order} deliveryName={order.delivery_method_name} />
          </Panel>
          <Panel id="address" title="Delivery address">
            <OrderAddress order={order} />
          </Panel>
        </div>
      </div>
    </div>
  )
}

function Panel({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  const headingId = `${id}-heading`
  return (
    <section aria-labelledby={headingId} className="border border-line bg-ivory p-5 sm:p-8">
      <h2 id={headingId} className="mb-4 text-2xl">
        {title}
      </h2>
      {children}
    </section>
  )
}
