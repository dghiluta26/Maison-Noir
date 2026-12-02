/** Order service: the ONLY place the UI reads the customer's orders (GET /api/orders/). */
import type { Order } from '../types/checkout'
import { authRequest } from './authService'

/** Own orders, newest first. */
export function getOrders(): Promise<Order[]> {
  return authRequest<Order[]>('/orders/')
}
