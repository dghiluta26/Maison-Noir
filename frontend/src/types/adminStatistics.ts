import type { ProductImage } from './catalog'
import type { OrderState } from '../utils/orders'

/** One order as the statistics need it. `paid_at` and `items` are empty unless it is a kept sale. */
export interface StatisticsOrder {
  created_at: string
  paid_at: string | null
  state: OrderState
  payment_status: 'unpaid' | 'paid' | 'refund_pending' | 'refunded'
  total: string
  items: StatisticsItem[]
}

export interface StatisticsItem {
  sku: string
  name: string
  quantity: number
  line_total: string
  product: { slug: string; category: string; collection: string; image: ProductImage | null } | null
}
