/** Administration catalogue types. They mirror the admin API (role "admin" only). */
import type { ProductDetail, ProductRating } from './catalog'

export interface AdminProduct extends Omit<ProductDetail, keyof ProductRating> {
  is_active: boolean
  created_at: string
  updated_at: string
}

/** Fields of the product form. `category` and `collection` are slugs. */
export interface ProductPayload {
  sku: string
  name: string
  category: string
  collection: string
  price: string
  stock_quantity: number
  is_active: boolean
  description: string
  tagline: string
  size: string
  burn_time: string
  includes: string
  notes_top: string
  notes_heart: string
  notes_base: string
  materials: string
  edition: string
  ritual: string
}

export interface AdminProductQuery {
  search?: string
  /** "true", "false", or empty for all. */
  is_active?: string
  /** 1-based page number. */
  page?: number
}

export interface AdminCategory {
  id: number
  name: string
  slug: string
  description: string
  sort_order: number
  product_count: number
}

export interface AdminCollection extends AdminCategory {
  tagline: string
  story: string
  image: string | null
  launch_year: number | null
}

export interface CategoryPayload {
  name: string
  description: string
  sort_order: number
}

export interface CollectionPayload extends CategoryPayload {
  tagline: string
  story: string
  launch_year: number | null
}
