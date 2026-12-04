/**
 * Checkout types. They mirror the delivery methods and orders APIs. Money
 * values are decimal strings in RON, always calculated by the server.
 */
import type { CartLine } from './cart'
import type { ProductSummary } from './catalog'

export interface DeliveryMethod {
  id: number
  code: string
  name: string
  cost: string
  /** Business days. */
  estimated_days_min: number
  estimated_days_max: number
  /** Free from this merchandise total; null = never free. */
  free_shipping_threshold: string | null
}

export interface OrderTotals {
  subtotal: string
  /** "" without a discount code. */
  discount_code: string
  discount_total: string
  delivery_cost: string
  total: string
  currency: 'RON'
}

/** Totals of the customer's cart with a delivery method (POST /orders/quote/). */
export interface CheckoutQuote extends OrderTotals {
  items: CartLine[]
  item_count: number
  delivery_method: DeliveryMethod
}

export interface OrderPayload {
  address_id: number
  delivery_method_id: number
  /** "" without a discount code. */
  discount_code: string
}

/** Copies taken when the order was created. */
export interface OrderItem {
  id: number
  product_name: string
  sku: string
  unit_price: string
  quantity: number
  line_total: string
  /** Null when the product is no longer sold. */
  product_slug: string | null
  primary_image: ProductSummary['primary_image']
}

/** New -> Paid -> Shipped -> Delivered, or Cancelled. */
export type OrderStatus = 'new' | 'paid' | 'shipped' | 'delivered' | 'cancelled'

export type RefundStatus = 'pending' | 'succeeded' | 'failed'

/** Refund of one payment; always the full amount. */
export interface OrderRefund {
  id: number
  amount: string
  currency: 'RON'
  status: RefundStatus
  paid_at: string | null
  refunded_at: string | null
}

export interface Order extends OrderTotals {
  number: string
  status: OrderStatus
  payment_status: 'unpaid' | 'paid' | 'refund_pending' | 'refunded'
  customer_email: string
  delivery_method_name: string
  shipping_full_name: string
  shipping_phone: string
  shipping_street: string
  shipping_street_line2: string
  shipping_city: string
  shipping_county: string
  shipping_postal_code: string
  shipping_country: string
  items: OrderItem[]
  created_at: string
  paid_at: string | null
  shipped_at: string | null
  delivered_at: string | null
  cancelled_at: string | null
  refunds: OrderRefund[]
  /** Until the order is shipped; a paid order is then refunded in full. */
  can_cancel: boolean
}
