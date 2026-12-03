/**
 * Order service: the ONLY place the UI reads and cancels the customer's orders.
 *
 *   GET  /api/orders/                   own orders
 *   GET  /api/orders/{number}/          one own order
 *   POST /api/orders/{number}/cancel/   cancels it; a paid order is refunded in full
 */
import type { Order } from '../types/checkout'
import { authRequest } from './authService'

/** Own orders, newest first. */
export function getOrders(): Promise<Order[]> {
  return authRequest<Order[]>('/orders/')
}

/** One own order. ApiError 404 when it does not exist or belongs to another customer. */
export function getOrder(number: string): Promise<Order> {
  return authRequest<Order>(`/orders/${encodeURIComponent(number)}/`)
}

export type CancelOutcome = 'cancelled' | 'refunded' | 'refund_pending' | 'unchanged'

/** Cancels an own order that was not shipped. ApiError 409 or 503 with a message for the customer. */
export function cancelOrder(number: string): Promise<{ outcome: CancelOutcome; order: Order }> {
  return authRequest(`/orders/${encodeURIComponent(number)}/cancel/`, { method: 'POST' })
}
