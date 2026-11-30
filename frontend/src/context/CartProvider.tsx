import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useAuth } from '../hooks/useAuth'
import * as cartService from '../services/cartService'
import { ApiError } from '../services/errors'
import type { Cart, CartLine, GuestCartItem, MergeAdjustment } from '../types/cart'
import { clearGuestCart, isGuestCartEvent, loadGuestCart, saveGuestCart } from '../utils/guestCart'
import { CartContext, type CartContextValue, type CartStatus } from './cartContext'

const EMPTY_CART: Cart = { items: [], item_count: 0, subtotal: '0.00', currency: 'RON', can_checkout: false }

/** Whose cart is shown: the visitor's guest cart or a customer's saved cart. */
type Owner = 'guest' | number

interface CartState {
  owner: Owner | null
  /** Which load produced this state (owner + reload count); another key means a load is running. */
  key: string | null
  status: CartStatus
  cart: Cart | null
}

/**
 * Holds the shopping bag for the whole app. Components read it with useCart().
 *
 * - Visitor: lines are kept in localStorage (ids and quantities) and priced by
 *   POST /cart/quote/.
 * - Customer: the saved cart from the API. At login a stored guest cart is merged
 *   first and removed from the browser only after the merge succeeded.
 * - Logout: the bag switches back to the (empty) guest cart; the customer's cart
 *   is never copied into the browser.
 */
export function CartProvider({ children }: { children: ReactNode }) {
  const { status: authStatus, user } = useAuth()
  const owner: Owner | null = authStatus === 'loading' ? null : authStatus === 'authenticated' && user ? user.id : 'guest'

  const [state, setState] = useState<CartState>({ owner: null, key: null, status: 'loading', cart: null })
  const [notices, setNotices] = useState<string[]>([])
  const [reloadCount, setReloadCount] = useState(0)
  const key = owner === null ? null : `${owner}:${reloadCount}`

  // The owner whose responses may still be applied; responses for anyone else are ignored.
  const ownerRef = useRef<Owner | null>(owner)
  useEffect(() => {
    ownerRef.current = owner
  }, [owner])
  // Bag changes run one after another, so two quick clicks cannot overwrite each other.
  const queue = useRef<Promise<unknown>>(Promise.resolve())

  const reload = useCallback(() => setReloadCount((n) => n + 1), [])

  // Load the bag whenever the session changes (start-up, login, logout, other account)
  // or reload() is called. Until it finishes, the bag is shown as loading (see below).
  useEffect(() => {
    if (owner === null) return
    let active = true
    loadCart(owner).then(
      ({ cart, messages }) => {
        if (!active) return
        setState({ owner, key, status: 'ready', cart })
        if (messages.length > 0) setNotices(messages)
      },
      () => active && setState({ owner, key, status: 'error', cart: null }),
    )
    return () => {
      active = false
    }
  }, [owner, key])

  // A guest cart changed in another tab: show the same bag here.
  useEffect(() => {
    if (owner !== 'guest') return
    function handleStorage(event: StorageEvent) {
      if (isGuestCartEvent(event)) reload()
    }
    window.addEventListener('storage', handleStorage)
    return () => window.removeEventListener('storage', handleStorage)
  }, [owner, reload])

  /** Runs one bag change after the previous one and shows the resulting cart. */
  const change = useCallback((run: (current: Owner) => Promise<Cart>) => {
    const current = ownerRef.current
    if (current === null) return Promise.reject(new ApiError('Your bag is still loading. Please try again.', 0))

    const next = queue.current.then(() => run(current))
    queue.current = next.catch(() => undefined)
    return next.then((cart) => {
      setState((previous) => (previous.owner === current ? { ...previous, status: 'ready', cart } : previous))
    })
  }, [])

  const addItem = useCallback(
    (productId: number, quantity: number) =>
      change((current) =>
        current === 'guest'
          ? changeGuestLine(productId, (existing) => existing + quantity)
          : cartService.addCartItem(productId, quantity),
      ),
    [change],
  )

  const setQuantity = useCallback(
    (line: CartLine, quantity: number) =>
      change((current) =>
        current === 'guest' || line.id === null
          ? changeGuestLine(line.product.id, () => quantity)
          : cartService.updateCartItem(line.id, quantity),
      ),
    [change],
  )

  const removeItem = useCallback(
    (line: CartLine) =>
      change((current) =>
        current === 'guest' || line.id === null
          ? changeGuestLine(line.product.id, () => 0)
          : cartService.removeCartItem(line.id),
      ),
    [change],
  )

  const dismissNotices = useCallback(() => setNotices([]), [])

  // Only the current owner's bag is ever shown: while another account's bag is
  // loading nothing is shown; while the same owner's bag reloads the old one stays visible.
  const sameOwner = state.owner === owner
  const visible = {
    status: sameOwner && state.key === key ? state.status : ('loading' as CartStatus),
    cart: sameOwner ? state.cart : null,
  }

  const value = useMemo<CartContextValue>(
    () => ({
      status: visible.status,
      cart: visible.cart,
      itemCount: visible.cart?.item_count ?? 0,
      notices,
      dismissNotices,
      addItem,
      setQuantity,
      removeItem,
      reload,
    }),
    [visible.status, visible.cart, notices, dismissNotices, addItem, setQuantity, removeItem, reload],
  )

  return <CartContext value={value}>{children}</CartContext>
}

// --- Loading ---------------------------------------------------------------------

async function loadCart(owner: Owner): Promise<{ cart: Cart; messages: string[] }> {
  const guest = loadGuestCart()

  if (owner === 'guest') {
    if (!guest) return { cart: EMPTY_CART, messages: [] }
    const quote = await cartService.quoteGuestCart(guest.items)
    if (quote.unavailable_product_ids.length === 0) return { cart: quote, messages: [] }
    saveGuestCart(guest.items.filter((item) => !quote.unavailable_product_ids.includes(item.product_id)))
    return { cart: quote, messages: [UNAVAILABLE_MESSAGE] }
  }

  if (!guest) return { cart: await cartService.getCart(), messages: [] }

  // Logged in with a guest bag: merge it first. If this fails, the guest bag stays
  // in the browser and the merge is retried (same merge id) on the next load.
  const { merge, ...cart } = await cartService.mergeGuestCart(guest.merge_id, guest.items)
  clearGuestCart()
  return { cart, messages: merge.adjustments.map(adjustmentMessage) }
}

// --- Guest changes ---------------------------------------------------------------

/**
 * Changes one guest line (0 removes it), checks the result with the server and
 * saves it only when every requested unit can be bought.
 */
async function changeGuestLine(productId: number, nextQuantity: (current: number) => number): Promise<Cart> {
  const items: GuestCartItem[] = loadGuestCart()?.items ?? []
  const current = items.find((item) => item.product_id === productId)?.quantity ?? 0
  const quantity = nextQuantity(current)

  if (quantity > cartService.MAX_LINE_QUANTITY) {
    throw new ApiError(`You can add at most ${cartService.MAX_LINE_QUANTITY} of one product.`, 400)
  }

  // Changed lines keep their place; new lines go to the end.
  let next: GuestCartItem[]
  if (quantity <= 0) next = items.filter((item) => item.product_id !== productId)
  else if (current > 0) next = items.map((item) => (item.product_id === productId ? { ...item, quantity } : item))
  else next = [...items, { product_id: productId, quantity }]

  if (next.length === 0) {
    saveGuestCart([])
    return EMPTY_CART
  }

  const quote = await cartService.quoteGuestCart(next)
  if (quantity > 0) {
    const line = quote.items.find((item) => item.product.id === productId)
    if (!line) throw new ApiError('This product is not available.', 409)
    if (quantity > line.available) {
      throw new ApiError(
        line.available === 0
          ? `${line.product.name} is out of stock.`
          : `Only ${line.available} of ${line.product.name} available.`,
        409,
      )
    }
  }

  saveGuestCart(next.filter((item) => !quote.unavailable_product_ids.includes(item.product_id)))
  return quote
}

// --- Messages ----------------------------------------------------------------------

const UNAVAILABLE_MESSAGE = 'A product in your bag is no longer available and was removed.'

function adjustmentMessage(adjustment: MergeAdjustment): string {
  if (adjustment.code === 'product_unavailable' || adjustment.name === null) return UNAVAILABLE_MESSAGE
  if (adjustment.added === 0) {
    return `${adjustment.name} was not added from your previous bag: no more units are available.`
  }
  return `${adjustment.name}: ${adjustment.added} of ${adjustment.requested} added from your previous bag (only ${adjustment.available} available).`
}
