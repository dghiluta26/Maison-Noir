/**
 * Wishlist service: the ONLY place the UI talks to the wishlist API.
 *
 *   GET    /api/wishlist/                       the customer's favourites, newest first
 *   POST   /api/wishlist/                       save a product (no change when already saved)
 *   DELETE /api/wishlist/{id}/                  remove a favourite
 *   POST   /api/wishlist/{id}/move-to-cart/     add one unit to the bag and remove the favourite
 *
 * Failures are raised as ApiError (409 = not enough stock / product unavailable).
 */
import type { Cart } from '../types/cart'
import type { WishlistItem } from '../types/wishlist'
import { authRequest } from './authService'

export function getWishlist(): Promise<WishlistItem[]> {
  return authRequest<WishlistItem[]>('/wishlist/')
}

export function addToWishlist(productId: number): Promise<WishlistItem> {
  return authRequest<WishlistItem>('/wishlist/', { method: 'POST', body: { product_id: productId } })
}

export function removeFromWishlist(itemId: number): Promise<void> {
  return authRequest<void>(`/wishlist/${itemId}/`, { method: 'DELETE' })
}

export function moveToCart(itemId: number): Promise<Cart> {
  return authRequest<Cart>(`/wishlist/${itemId}/move-to-cart/`, { method: 'POST' })
}
