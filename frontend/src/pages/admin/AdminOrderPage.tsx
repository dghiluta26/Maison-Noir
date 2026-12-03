import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { OrderAddress, OrderItemList, OrderStatusBadge, OrderTimeline, RefundInfo } from '../../components/account/OrderParts'
import { AdminError, AdminLoading } from '../../components/admin/AdminStates'
import { OrderActions } from '../../components/admin/OrderActions'
import { TotalsList } from '../../components/checkout/CheckoutParts'
import { Panel } from '../../components/ui/Panel'
import { StatusMessage } from '../../components/ui/StatusMessage'
import { useAsync } from '../../hooks/useAsync'
import { getAdminOrder } from '../../services/adminOrderService'
import { isNotFound, isUnauthorized } from '../../services/errors'
import type { AdminOrder, AdminPayment } from '../../types/admin'
import { formatPrice } from '../../utils/format'
import { formatDate } from '../../utils/orders'

const PAYMENT_LABEL: Record<AdminPayment['status'], string> = {
  pending: 'Pending',
  succeeded: 'Succeeded',
  failed: 'Failed',
  expired: 'Expired',
  cancelled: 'Cancelled',
}

export function AdminOrderPage() {
  const { number = '' } = useParams()
  const order = useAsync(() => getAdminOrder(number), [number])

  if (order.status === 'loading') return <AdminLoading label="Loading the order…" />
  if (order.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(order.error)) return null
    if (!isNotFound(order.error)) return <AdminError title="We couldn't load the order" onRetry={order.retry} />
    return (
      <StatusMessage
        title="Order not found"
        action={
          <Link to="/admin/orders" className="btn-primary">
            All orders
          </Link>
        }
      >
        There is no order with this number.
      </StatusMessage>
    )
  }
  return <OrderView key={order.data.number} loaded={order.data} />
}

function OrderView({ loaded }: { loaded: AdminOrder }) {
  // Replaced after each status change.
  const [order, setOrder] = useState(loaded)

  return (
    <>
      <title>{`Order ${order.number} — MAISON NOIR administration`}</title>
      <p className="eyebrow">
        <Link to="/admin/orders" className="hover:text-burgundy">
          Orders
        </Link>
      </p>
      <h1 className="mt-2 text-3xl break-words sm:text-5xl">{order.number}</h1>
      <p className="mt-3 flex flex-wrap items-center gap-3 text-sm text-espresso-soft">
        Placed on {formatDate(order.created_at)} <OrderStatusBadge order={order} />
      </p>

      <div className="mt-8">
        <OrderActions order={order} onChange={setOrder} />
      </div>
      <div className="mt-10">
        <OrderTimeline order={order} />
      </div>

      <div className="mt-12 grid items-start gap-8 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div className="space-y-8">
          <Panel title="Products">
            <OrderItemList order={order} />
          </Panel>
          <Panel title="Payments">
            {order.payments.length === 0 ? (
              <p className="text-sm text-espresso-soft">No payment was started.</p>
            ) : (
              <ul className="divide-y divide-line">
                {order.payments.map((payment) => (
                  <li key={payment.id} className="py-4 first:pt-0 last:pb-0">
                    <PaymentInfo payment={payment} />
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>

        <div className="space-y-8">
          {order.refunds.length > 0 && (
            <Panel title="Refund">
              <div className="space-y-5">
                {order.refunds.map((refund) => (
                  <RefundInfo key={refund.id} refund={refund} forAdmin />
                ))}
              </div>
            </Panel>
          )}
          <Panel title="Summary">
            <TotalsList totals={order} deliveryName={order.delivery_method_name} />
          </Panel>
          <Panel title="Customer">
            <p className="text-sm break-words">
              {order.customer.first_name} {order.customer.last_name}
            </p>
            <p className="mt-1 text-sm break-all text-espresso-soft">{order.customer.email}</p>
          </Panel>
          <Panel title="Delivery address">
            <OrderAddress order={order} />
          </Panel>
        </div>
      </div>
    </>
  )
}

function PaymentInfo({ payment }: { payment: AdminPayment }) {
  return (
    <div className="text-sm">
      <p className="flex flex-wrap justify-between gap-x-4 gap-y-1 font-semibold">
        <span>{PAYMENT_LABEL[payment.status]}</span>
        <span>{formatPrice(payment.amount)}</span>
      </p>
      <p className="mt-1 text-espresso-soft">
        {payment.paid_at ? `Paid on ${formatDate(payment.paid_at)}` : `Started on ${formatDate(payment.created_at)}`}
      </p>
      {payment.stripe_payment_intent_id && (
        <p className="mt-1 text-xs break-all text-espresso-soft">Stripe: {payment.stripe_payment_intent_id}</p>
      )}
    </div>
  )
}
