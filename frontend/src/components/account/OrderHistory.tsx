import { Link } from 'react-router'
import type { Order } from '../../types/checkout'
import { formatPrice } from '../../utils/format'
import { formatDate, isPayable } from '../../utils/orders'
import { OrderAddress, OrderItemList, OrderStatusBadge } from './OrderParts'

/** Orders newest first; each one expands to show its items and totals. */
export function OrderHistory({ orders }: { orders: Order[] }) {
  if (orders.length === 0) {
    return (
      <div className="border border-line bg-ivory px-6 py-12 text-center">
        <p className="font-serif text-2xl">No orders yet</p>
        <p className="mt-2 text-sm text-espresso-soft">Your orders will appear here once you have placed one.</p>
        <Link to="/products" className="btn-primary mt-8">
          Discover the collections
        </Link>
      </div>
    )
  }

  return (
    <ul className="space-y-4">
      {orders.map((order, index) => (
        <li key={order.number}>
          <OrderCard order={order} defaultOpen={index === 0} />
        </li>
      ))}
    </ul>
  )
}

function OrderCard({ order, defaultOpen }: { order: Order; defaultOpen: boolean }) {
  const itemCount = order.items.reduce((sum, item) => sum + item.quantity, 0)

  return (
    <details open={defaultOpen} className="group border border-line bg-ivory">
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-6 gap-y-3 px-5 py-4 sm:px-6 [&::-webkit-details-marker]:hidden">
        <div className="min-w-0 flex-1">
          <p className="eyebrow">Order</p>
          <p className="mt-1 font-serif text-xl">{order.number}</p>
        </div>
        <div className="hidden sm:block">
          <p className="eyebrow">Placed</p>
          <p className="mt-1 text-sm">{formatDate(order.created_at)}</p>
        </div>
        <OrderStatusBadge order={order} />
        {order.status === 'new' && <span className="text-xs text-espresso-soft">Awaiting payment</span>}
        <p className="w-24 text-right text-sm font-semibold">{formatPrice(order.total)}</p>
        <span aria-hidden="true" className="text-champagne transition-transform duration-200 group-open:rotate-180">
          ⌄
        </span>
      </summary>

      <div className="border-t border-line px-5 py-5 sm:px-6">
        {isPayable(order) && (
          <Link to={`/checkout/payment/${order.number}`} className="btn-primary mb-6 w-full sm:w-auto">
            Pay now
          </Link>
        )}
        <p className="text-xs text-espresso-soft sm:hidden">Placed {formatDate(order.created_at)}</p>

        <OrderItemList order={order} />

        <dl className="mt-2 space-y-2 border-t border-line pt-4 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-espresso-soft">
              Subtotal ({itemCount} {itemCount === 1 ? 'item' : 'items'})
            </dt>
            <dd>{formatPrice(order.subtotal)}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-espresso-soft">{order.delivery_method_name}</dt>
            <dd>{Number(order.delivery_cost) === 0 ? 'Free' : formatPrice(order.delivery_cost)}</dd>
          </div>
          {Number(order.discount_total) > 0 && (
            <div className="flex justify-between gap-4">
              <dt className="min-w-0 break-words text-espresso-soft">
                {order.discount_code ? `Discount (${order.discount_code})` : 'Discount'}
              </dt>
              <dd>−{formatPrice(order.discount_total)}</dd>
            </div>
          )}
          <div className="flex justify-between gap-4 border-t border-line pt-3 font-semibold">
            <dt>Total</dt>
            <dd>{formatPrice(order.total)}</dd>
          </div>
        </dl>

        <div className="mt-5 border-t border-line pt-4 text-sm">
          <p className="eyebrow">Delivery address</p>
          <div className="mt-2">
            <OrderAddress order={order} />
          </div>
        </div>

        <Link to={`/account/orders/${order.number}`} className="btn-outline mt-6 w-full sm:w-auto">
          Order details
        </Link>
      </div>
    </details>
  )
}
