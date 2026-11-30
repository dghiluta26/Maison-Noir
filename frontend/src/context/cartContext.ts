import { createContext } from 'react'
import type { Cart, CartLine } from '../types/cart'

/**
 * - loading: the cart is being priced or merged (also right after login)
 * - ready:   `cart` is the current cart, priced by the server
 * - error:   the cart could not be loaded; `reload()` tries again
 */
export type CartStatus = 'loading' | 'ready' | 'error'

export interface CartContextValue {
  status: CartStatus
  cart: Cart | null
  /** Units in the bag (0 while loading), for the header count. */
  itemCount: number
  /** Messages for the customer, e.g. products reduced or removed when the guest cart was merged. */
  notices: string[]
  dismissNotices: () => void
  /**
   * Adds units of a product (on top of what is already in the bag).
   * Rejects with ApiError: 409 not enough stock / not available, 0 network.
   */
  addItem: (productId: number, quantity: number) => Promise<void>
  /** Sets a line's quantity. Rejects like addItem. */
  setQuantity: (line: CartLine, quantity: number) => Promise<void>
  removeItem: (line: CartLine) => Promise<void>
  reload: () => void
}

export const CartContext = createContext<CartContextValue | null>(null)
