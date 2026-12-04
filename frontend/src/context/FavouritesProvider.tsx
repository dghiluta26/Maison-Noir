import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useAuth } from '../hooks/useAuth'
import { useCart } from '../hooks/useCart'
import { isNotFound } from '../services/errors'
import * as wishlistService from '../services/wishlistService'
import type { WishlistItem } from '../types/wishlist'
import { FavouritesContext, type FavouritesContextValue } from './favouritesContext'

interface FavouritesState {
  /** Customer these favourites belong to; they are never shown to another one. */
  userId: number | null
  status: FavouritesContextValue['status']
  items: WishlistItem[]
}

/** Holds the customer's favourites for the whole app. Components read them with useFavourites(). */
export function FavouritesProvider({ children }: { children: ReactNode }) {
  const { status: authStatus, user } = useAuth()
  const { reload: reloadCart } = useCart()
  const userId = user?.id ?? null
  const [state, setState] = useState<FavouritesState>({ userId: null, status: 'loading', items: [] })
  const [reloadCount, setReloadCount] = useState(0)

  const reload = useCallback(() => setReloadCount((n) => n + 1), [])

  useEffect(() => {
    if (userId === null) return
    let active = true
    wishlistService.getWishlist().then(
      (items) => active && setState({ userId, status: 'ready', items }),
      // After a failed reload, the favourites already loaded stay visible.
      () =>
        active &&
        setState((previous) =>
          previous.userId === userId && previous.status === 'ready' ? previous : { userId, status: 'error', items: [] },
        ),
    )
    return () => {
      active = false
    }
  }, [userId, reloadCount])

  /** Changes the list, unless another customer has signed in meanwhile. */
  const update = useCallback(
    (change: (items: WishlistItem[]) => WishlistItem[]) =>
      setState((previous) => (previous.userId === userId ? { ...previous, items: change(previous.items) } : previous)),
    [userId],
  )

  const add = useCallback(
    async (productId: number) => {
      const added = await wishlistService.addToWishlist(productId)
      update((items) => [added, ...items.filter((item) => item.id !== added.id)])
    },
    [update],
  )

  const remove = useCallback(
    async (item: WishlistItem) => {
      try {
        await wishlistService.removeFromWishlist(item.id)
      } catch (error) {
        // Already removed in another tab.
        if (!isNotFound(error)) throw error
      }
      update((items) => items.filter((other) => other.id !== item.id))
    },
    [update],
  )

  const moveToBag = useCallback(
    async (item: WishlistItem) => {
      try {
        await wishlistService.moveToCart(item.id)
      } catch (error) {
        // Sold out, no longer sold or removed in another tab: show the current state.
        reload()
        throw error
      }
      update((items) => items.filter((other) => other.id !== item.id))
      reloadCart()
    },
    [update, reload, reloadCart],
  )

  const own = state.userId === userId
  const visitor = authStatus !== 'loading' && userId === null
  const status = visitor ? 'ready' : own ? state.status : 'loading'
  const items = useMemo(() => (userId !== null && own ? state.items : []), [userId, own, state.items])

  const value = useMemo<FavouritesContextValue>(
    () => ({ status, items, add, remove, moveToBag, reload }),
    [status, items, add, remove, moveToBag, reload],
  )

  return <FavouritesContext value={value}>{children}</FavouritesContext>
}
