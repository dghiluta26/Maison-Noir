/**
 * Cart types — mirror the JSON of the cart API (docs/api/cart.md).
 * Every price and total is calculated by the server; the browser only keeps
 * product ids and quantities.
 */
import type { ProductRating, ProductSummary } from './catalog'

/** ok · quantity above the available stock · product no longer sold. */
export type CartLineStatus = 'ok' | 'insufficient_stock' | 'unavailable'

export interface CartLine {
  /** Saved cart line id (for update/remove); null in a guest quote. */
  id: number | null
  product: Omit<ProductSummary, keyof ProductRating>
  quantity: number
  /** Decimal strings in RON, e.g. "590.00". */
  unit_price: string
  line_total: string
  /** Units that can be bought now (stock minus checkout reservations). */
  available: number
  status: CartLineStatus
}

export interface Cart {
  items: CartLine[]
  item_count: number
  subtotal: string
  currency: 'RON'
  /** True only when the cart has lines and every line is "ok". */
  can_checkout: boolean
}

/** POST /cart/quote/ also lists guest products that are unknown or no longer sold. */
export interface GuestQuote extends Cart {
  unavailable_product_ids: number[]
}

/** A guest line that could not be merged in full at login. */
export interface MergeAdjustment {
  product_id: number
  name: string | null
  code: 'insufficient_stock' | 'product_unavailable'
  requested: number
  added: number
  available: number
}

export interface MergedCart extends Cart {
  merge: {
    already_merged: boolean
    adjustments: MergeAdjustment[]
  }
}

/** What the browser stores for a guest: identifiers and quantities only. */
export interface GuestCartItem {
  product_id: number
  quantity: number
}
