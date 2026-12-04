import { createContext } from 'react'
import type { WishlistItem } from '../types/wishlist'

export interface FavouritesContextValue {
  /** Always "ready" and empty for a visitor. */
  status: 'loading' | 'ready' | 'error'
  items: WishlistItem[]
  /** These reject with ApiError. */
  add: (productId: number) => Promise<void>
  remove: (item: WishlistItem) => Promise<void>
  /** Adds one unit to the bag; the favourite stays when the bag refuses it. */
  moveToBag: (item: WishlistItem) => Promise<void>
  reload: () => void
}

export const FavouritesContext = createContext<FavouritesContextValue | null>(null)
