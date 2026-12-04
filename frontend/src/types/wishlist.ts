import type { ProductSummary } from './catalog'

/** Saved favourite (GET /api/wishlist/). */
export interface WishlistItem {
  id: number
  product: ProductSummary
  /** False when the product is no longer sold: it has no product page. */
  is_active: boolean
  created_at: string
}
