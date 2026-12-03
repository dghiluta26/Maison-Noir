/** Order service: the ONLY place the UI reads the customer's orders (GET /api/orders/, GET /api/orders/{number}/). */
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
