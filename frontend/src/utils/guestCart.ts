/**
 * Guest cart in localStorage: product ids and quantities only (never prices
 * or tokens), so it survives a page refresh. It is merged into the customer's
 * saved cart at login and removed only after the merge succeeded.
 *
 * `merge_id` identifies this exact guest cart: a retried merge with the same
 * id is not added twice by the server. It changes whenever the items change.
 */
import type { GuestCartItem } from '../types/cart'
import { MAX_LINE_QUANTITY } from '../services/cartService'

const STORAGE_KEY = 'mn_guest_cart'

export interface GuestCart {
  merge_id: string
  items: GuestCartItem[]
}

function isValidItem(value: unknown): value is GuestCartItem {
  if (typeof value !== 'object' || value === null) return false
  const { product_id: productId, quantity } = value as Record<string, unknown>
  return (
    Number.isInteger(productId) &&
    (productId as number) > 0 &&
    Number.isInteger(quantity) &&
    (quantity as number) >= 1 &&
    (quantity as number) <= MAX_LINE_QUANTITY
  )
}

/** The stored guest cart; invalid or tampered entries are dropped. */
export function loadGuestCart(): GuestCart | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const data: unknown = JSON.parse(raw)
    if (typeof data !== 'object' || data === null) return null
    const { merge_id: mergeId, items } = data as Record<string, unknown>
    const valid = Array.isArray(items) ? items.filter(isValidItem) : []
    if (typeof mergeId !== 'string' || valid.length === 0) return null
    return { merge_id: mergeId, items: valid }
  } catch {
    return null // storage disabled or unreadable JSON: behave as an empty cart
  }
}

/** Saves the items with a new merge id; an empty list removes the guest cart. */
export function saveGuestCart(items: GuestCartItem[]): void {
  if (items.length === 0) {
    clearGuestCart()
    return
  }
  const cart: GuestCart = { merge_id: crypto.randomUUID(), items }
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(cart))
  } catch {
    // Storage full or disabled: the cart still works until the page is reloaded.
  }
}

export function clearGuestCart(): void {
  try {
    window.localStorage.removeItem(STORAGE_KEY)
  } catch {
    // Nothing to clear.
  }
}

/** True when a `storage` event (another tab) changed the guest cart. */
export function isGuestCartEvent(event: StorageEvent): boolean {
  return event.key === STORAGE_KEY || event.key === null
}
