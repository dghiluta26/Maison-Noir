import type { Order, OrderRefund, RefundStatus } from '../types/checkout'

const dateFormat = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })

/** Formats an API date and time such as "2026-12-03T19:03:26Z" as "3 December 2026". */
export function formatDate(value: string): string {
  return dateFormat.format(new Date(value))
}

export type OrderState = Order['status'] | 'refund_pending' | 'refunded'

export const ORDER_STATE_LABEL: Record<OrderState, string> = {
  new: 'New',
  paid: 'Paid',
  shipped: 'Shipped',
  delivered: 'Delivered',
  cancelled: 'Cancelled',
  refund_pending: 'Refund pending',
  refunded: 'Refunded',
}

export const REFUND_LABEL: Record<RefundStatus, string> = {
  pending: 'Refund pending',
  succeeded: 'Refunded',
  failed: 'Refund failed',
}

/**
 * What the customer sees as the state of the order. While a refund is pending the order
 * is still "paid" on the server. A cancelled order can have a refund although it stayed
 * unpaid: a late payment that was returned.
 */
export function orderState(order: Pick<Order, 'status' | 'payment_status' | 'refunds'>): OrderState {
  if (order.payment_status === 'refund_pending') return 'refund_pending'
  if (order.status !== 'cancelled') return order.status
  if (order.refunds.some((refund) => refund.status === 'pending')) return 'refund_pending'
  if (order.payment_status === 'refunded') return 'refunded'
  return order.refunds.length > 0 && order.refunds.every((refund) => refund.status === 'succeeded')
    ? 'refunded'
    : 'cancelled'
}

export function isPayable(order: Order): boolean {
  return order.status === 'new' && order.payment_status === 'unpaid'
}

export interface TimelineStep {
  label: string
  /** Null when the step has not happened, or has no date. */
  date: string | null
  done: boolean
}

/** New -> Paid -> Shipped -> Delivered, or the steps of a cancelled order. */
export function orderTimeline(order: Order): TimelineStep[] {
  const placed = { label: 'New', date: order.created_at, done: true }
  const paid = { label: 'Paid', date: order.paid_at, done: order.paid_at !== null }

  if (order.status === 'cancelled') {
    const steps = [placed, ...(order.paid_at ? [paid] : [])]
    steps.push({ label: 'Cancelled', date: order.cancelled_at, done: true })
    const state = orderState(order)
    if (state !== 'cancelled') {
      const refunded = state === 'refunded'
      steps.push({ label: 'Refunded', date: refunded ? lastRefundDate(order.refunds) : null, done: refunded })
    }
    return steps
  }
  if (order.payment_status === 'refund_pending') {
    return [
      placed,
      paid,
      { label: 'Refund pending', date: null, done: true },
      { label: 'Refunded and cancelled', date: null, done: false },
    ]
  }
  return [
    placed,
    paid,
    { label: 'Shipped', date: order.shipped_at, done: order.shipped_at !== null },
    { label: 'Delivered', date: order.delivered_at, done: order.delivered_at !== null },
  ]
}

function lastRefundDate(refunds: OrderRefund[]): string | null {
  const dates = refunds.flatMap((refund) => refund.refunded_at ?? [])
  return dates.sort().at(-1) ?? null
}

export interface CustomerRefund {
  order: Order
  refund: OrderRefund
}

/** Every refund of the customer: those in progress first, then the newest. */
export function customerRefunds(orders: Order[]): CustomerRefund[] {
  const refunds = orders.flatMap((order) => order.refunds.map((refund) => ({ order, refund })))
  return refunds.sort(
    (a, b) =>
      Number(b.refund.status === 'pending') - Number(a.refund.status === 'pending') ||
      refundTime(b.refund) - refundTime(a.refund),
  )
}

function refundTime(refund: OrderRefund): number {
  return Date.parse(refund.refunded_at ?? refund.paid_at ?? '') || 0
}
