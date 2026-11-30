/**
 * Cart service — the ONLY place the UI talks to the cart API (docs/api/cart.md).
 *
 *   POST   /api/cart/quote/          public: prices a guest cart
 *   GET    /api/cart/                customer's saved cart
 *   POST   /api/cart/items/          add a product (quantity is added to the line)
 *   PATCH  /api/cart/items/{id}/     set a line's quantity
 *   DELETE /api/cart/items/{id}/     remove a line
 *   POST   /api/cart/merge/          merge the guest cart at login (safe to retry)
 *
 * Every call resolves with the whole cart priced by the server.
 * Failures are raised as ApiError (409 = not enough stock / product unavailable).
 */
import type { Cart, GuestCartItem, GuestQuote, MergedCart } from '../types/cart'
import { apiRequest } from './apiClient'
import { authRequest } from './authService'

/** Maximum units of one product in a cart line (same limit as the server). */
export const MAX_LINE_QUANTITY = 99

export function quoteGuestCart(items: GuestCartItem[]): Promise<GuestQuote> {
  return apiRequest<GuestQuote>('/cart/quote/', { method: 'POST', body: { items } })
}

export function getCart(): Promise<Cart> {
  return authRequest<Cart>('/cart/')
}

export function addCartItem(productId: number, quantity: number): Promise<Cart> {
  return authRequest<Cart>('/cart/items/', { method: 'POST', body: { product_id: productId, quantity } })
}

export function updateCartItem(itemId: number, quantity: number): Promise<Cart> {
  return authRequest<Cart>(`/cart/items/${itemId}/`, { method: 'PATCH', body: { quantity } })
}

export function removeCartItem(itemId: number): Promise<Cart> {
  return authRequest<Cart>(`/cart/items/${itemId}/`, { method: 'DELETE' })
}

export function mergeGuestCart(mergeId: string, items: GuestCartItem[]): Promise<MergedCart> {
  return authRequest<MergedCart>('/cart/merge/', { method: 'POST', body: { merge_id: mergeId, items } })
}
