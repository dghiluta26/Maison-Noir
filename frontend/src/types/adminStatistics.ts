import type { OrderState } from '../utils/orders'
import type { ProductImage } from './catalog'

/** Both days are included: "2026-11-30". */
export interface Period {
  from: string
  to: string
}

export interface DailySales {
  /** Day in the store's time zone: "2026-11-30". */
  date: string
  revenue: string
  order_count: number
}

export interface TopProduct {
  sku: string
  name: string
  units: number
  revenue: string
  product: { slug: string; primary_image: ProductImage | null }
}

export interface UnitsSold {
  name: string
  slug: string
  units: number
}

/** GET /api/admin/dashboard/. Money is a decimal string in RON. */
export interface SalesStatistics extends Period {
  currency: 'RON'
  revenue: string
  order_count: number
  average_order_value: string
  products_sold: number
  refunded: string
  daily_sales: DailySales[]
  top_products: TopProduct[]
  categories: UnitsSold[]
  collections: UnitsSold[]
  orders_by_state: { state: OrderState; order_count: number }[]
}
