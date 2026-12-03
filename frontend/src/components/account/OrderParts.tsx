import { Link } from 'react-router'
import type { Order, OrderRefund } from '../../types/checkout'
import { formatPrice } from '../../utils/format'
import { formatDate, ORDER_STATE_LABEL, orderState, orderTimeline, REFUND_LABEL, type OrderState } from '../../utils/orders'
import { ProductImageFrame } from '../catalog/ProductImageFrame'

const STATE_CLASS: Record<OrderState, string> = {
  new: 'border border-taupe text-espresso-soft',
  paid: 'border border-champagne bg-champagne/15 text-espresso',
  shipped: 'bg-espresso text-ivory',
  delivered: 'bg-burgundy text-ivory',
  cancelled: 'border border-line text-espresso-soft',
  refund_pending: 'border border-burgundy text-burgundy',
  refunded: 'border border-line text-espresso-soft',
}

export function OrderStatusBadge({ order }: { order: Pick<Order, 'status' | 'payment_status' | 'refunds'> }) {
  const state = orderState(order)
  return (
    <span
      className={`inline-block whitespace-nowrap px-2.5 py-1 text-[0.7rem] font-semibold tracking-[0.12em] uppercase ${STATE_CLASS[state]}`}
    >
      {ORDER_STATE_LABEL[state]}
    </span>
  )
}

/** Steps of the order: one under another on small screens, side by side on larger ones. */
export function OrderTimeline({ order }: { order: Order }) {
  const steps = orderTimeline(order)
  const current = steps.findLastIndex((step) => step.done)
  return (
    <ol className="space-y-5 sm:flex sm:space-y-0" aria-label="Order status">
      {steps.map((step, index) => (
        <li
          key={step.label}
          aria-current={index === current ? 'step' : undefined}
          className={`flex gap-4 sm:flex-1 sm:flex-col sm:border-t-2 sm:pt-4 sm:pr-4 ${
            step.done ? 'sm:border-burgundy' : 'sm:border-line'
          }`}
        >
          <span
            aria-hidden="true"
            className={`mt-1 h-3 w-3 shrink-0 rounded-full border sm:hidden ${
              step.done ? 'border-burgundy bg-burgundy' : 'border-taupe'
            }`}
          />
          <span>
            <span className={`block text-sm ${step.done ? 'font-semibold' : 'text-espresso-soft'}`}>
              {step.label}
              {!step.done && <span className="sr-only"> (not yet)</span>}
            </span>
            {step.date && <span className="mt-1 block text-xs text-espresso-soft">{formatDate(step.date)}</span>}
          </span>
        </li>
      ))}
    </ol>
  )
}

/** Products as they were when the order was placed. */
export function OrderItemList({ order }: { order: Order }) {
  return (
    <ul className="divide-y divide-line">
      {order.items.map((item) => (
        <li key={item.id} className="flex items-center gap-4 py-4 first:pt-0">
          <div className="w-16 shrink-0 sm:w-20">
            <ProductImageFrame image={item.primary_image} productName={item.product_name} />
          </div>
          <div className="min-w-0 flex-1">
            {item.product_slug ? (
              <Link to={`/products/${item.product_slug}`} className="font-serif text-lg leading-snug hover:text-burgundy">
                {item.product_name}
              </Link>
            ) : (
              <p className="font-serif text-lg leading-snug">{item.product_name}</p>
            )}
            <p className="mt-1 text-xs text-espresso-soft">
              {item.quantity} × {formatPrice(item.unit_price)}
            </p>
          </div>
          <p className="text-sm font-semibold">{formatPrice(item.line_total)}</p>
        </li>
      ))}
    </ul>
  )
}

export function OrderAddress({ order }: { order: Order }) {
  return (
    <address className="text-sm leading-relaxed break-words text-espresso-soft not-italic">
      <p>
        {order.shipping_full_name}, {order.shipping_phone}
      </p>
      <p>
        {order.shipping_street}
        {order.shipping_street_line2 && `, ${order.shipping_street_line2}`}
      </p>
      <p>
        {order.shipping_postal_code} {order.shipping_city}, {order.shipping_county}
      </p>
    </address>
  )
}

const REFUND_TEXT: Record<OrderRefund['status'], string> = {
  pending: 'The refund was requested and is being processed.',
  succeeded: 'The full amount was returned to your card.',
  failed: 'The refund could not be completed. No money was returned.',
}

export function RefundInfo({ refund, forAdmin = false }: { refund: OrderRefund; forAdmin?: boolean }) {
  return (
    <div className="text-sm">
      <p className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 font-semibold">
        <span>{REFUND_LABEL[refund.status]}</span>
        <span>{formatPrice(refund.amount)}</span>
      </p>
      <p className="mt-1 leading-relaxed text-espresso-soft">
        {refund.status === 'succeeded' && forAdmin
          ? "The full amount was returned to the customer's card."
          : REFUND_TEXT[refund.status]}
        {refund.refunded_at && ` Confirmed on ${formatDate(refund.refunded_at)}.`}
      </p>
    </div>
  )
}
