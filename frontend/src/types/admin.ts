/** Administration types. They mirror the admin API (role "admin" only). */
import type { Order, OrderStatus } from './checkout'

export interface AdminOrderSummary {
  number: string
  status: OrderStatus
  payment_status: Order['payment_status']
  customer_email: string
  shipping_full_name: string
  item_count: number
  total: string
  currency: 'RON'
  created_at: string
  allowed_transitions: OrderStatus[]
}

export interface AdminPayment {
  id: number
  amount: string
  currency: 'RON'
  status: 'pending' | 'succeeded' | 'failed' | 'expired' | 'cancelled'
  refund_status: 'none' | 'pending' | 'succeeded' | 'failed'
  stripe_payment_intent_id: string | null
  stripe_refund_id: string | null
  created_at: string
  paid_at: string | null
  refunded_at: string | null
}

/** One order; `refunds` and `can_cancel` are worked out from the admin fields. */
export interface AdminOrder extends Order {
  customer: { id: number; email: string; first_name: string; last_name: string }
  payments: AdminPayment[]
  /** Statuses the administrator may choose now. Paid is never one of them. */
  allowed_transitions: OrderStatus[]
  /** A pending refund can be sent or checked again by repeating the cancellation. */
  can_retry_refund: boolean
}

/** Query parameters of GET /api/admin/orders/. Empty values are not sent. */
export interface AdminOrderQuery {
  search?: string
  status?: string
  payment_status?: string
  /** 1-based page number. */
  page?: number
}

export interface AdminCustomer {
  id: number
  email: string
  first_name: string
  last_name: string
  phone_number: string
  is_active: boolean
  date_joined: string
  last_login: string | null
  order_count: number
  paid_order_count: number
  address_count: number
}

/** Result of a status change. */
export type AdminOrderOutcome = 'shipped' | 'delivered' | 'cancelled' | 'refunded' | 'refund_pending' | 'unchanged'

export interface AdminReview {
  id: number
  product: { id: number; sku: string; name: string; slug: string }
  customer: { id: number; email: string; first_name: string; last_name: string }
  rating: number
  comment: string
  /** A hidden review is not shown in the shop and does not count in the average. */
  is_hidden: boolean
  created_at: string
  updated_at: string
}

/** Query parameters of GET /api/admin/reviews/. Empty values are not sent. */
export interface AdminReviewQuery {
  search?: string
  /** "true", "false" or "". */
  is_hidden?: string
  /** "1" to "5", or "". */
  rating?: string
  /** 1-based page number. */
  page?: number
}
