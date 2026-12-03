/**
 * Admin order service: the ONLY place the administration reads and changes orders.
 *
 *   GET  /api/admin/orders/                   ?search= &status= &payment_status= &page=
 *   GET  /api/admin/orders/{number}/
 *   POST /api/admin/orders/{number}/status/   {"status": "shipped" | "delivered" | "cancelled"}
 *
 * The server allows only administrators (403) and only the allowed transitions (409).
 */
import type { AdminOrder, AdminOrderOutcome, AdminOrderQuery, AdminOrderSummary } from '../types/admin'
import type { Paginated } from '../types/catalog'
import type { OrderRefund, OrderStatus } from '../types/checkout'
import { authRequest } from './authService'

export const ADMIN_ORDERS_PAGE_SIZE = 20

export function getAdminOrders(query: AdminOrderQuery): Promise<Paginated<AdminOrderSummary>> {
  const params = new URLSearchParams({ page_size: String(ADMIN_ORDERS_PAGE_SIZE) })
  for (const [name, value] of Object.entries(query)) {
    if (value) params.set(name, String(value))
  }
  return authRequest(`/admin/orders/?${params}`)
}

export async function getAdminOrder(number: string): Promise<AdminOrder> {
  return withRefunds(await authRequest<AdminOrderData>(`/admin/orders/${encodeURIComponent(number)}/`))
}

/** ApiError 409 or 503 with a message for the administrator when the change is not possible. */
export async function setOrderStatus(
  number: string,
  status: OrderStatus,
): Promise<{ outcome: AdminOrderOutcome; order: AdminOrder }> {
  const result = await authRequest<{ outcome: AdminOrderOutcome; order: AdminOrderData }>(
    `/admin/orders/${encodeURIComponent(number)}/status/`,
    { method: 'POST', body: { status } },
  )
  return { outcome: result.outcome, order: withRefunds(result.order) }
}

type AdminOrderData = Omit<AdminOrder, 'refunds' | 'can_cancel'>

function withRefunds(order: AdminOrderData): AdminOrder {
  const refunds = order.payments.flatMap<OrderRefund>(({ id, amount, currency, refund_status, paid_at, refunded_at }) =>
    refund_status === 'none' ? [] : [{ id, amount, currency, status: refund_status, paid_at, refunded_at }],
  )
  return { ...order, refunds, can_cancel: order.allowed_transitions.includes('cancelled') }
}
