import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { useFavourites } from '../../hooks/useFavourites'
import { ApiError } from '../../services/errors'
import type { WishlistItem } from '../../types/wishlist'
import { ProductCard } from '../catalog/ProductCard'
import { productGridClass, ProductGridSkeleton } from '../catalog/ProductGrid'
import { StatusMessage } from '../ui/StatusMessage'

/** "Favourites" section of the account. */
export function Favourites() {
  const { status, items, remove, moveToBag, reload } = useFavourites()
  const [message, setMessage] = useState<{ text: string; inBag: boolean } | null>(null)
  const messageRef = useRef<HTMLParagraphElement>(null)

  // Prices and stock may have changed since the favourites were loaded.
  useEffect(() => reload(), [reload])

  // The button that had the focus is gone with its card.
  useEffect(() => {
    if (message) messageRef.current?.focus()
  }, [message])

  async function handleRemove(item: WishlistItem) {
    await remove(item)
    setMessage({ text: `${item.product.name} was removed from your favourites.`, inBag: false })
  }

  async function handleMove(item: WishlistItem) {
    await moveToBag(item)
    setMessage({ text: `${item.product.name} was moved to your bag.`, inBag: true })
  }

  if (status === 'loading') return <ProductGridSkeleton count={4} />

  if (status === 'error') {
    return (
      <StatusMessage
        role="alert"
        title="We couldn't load your favourites"
        action={
          <button type="button" className="btn-outline" onClick={reload}>
            Try again
          </button>
        }
      >
        Please check your connection and try again.
      </StatusMessage>
    )
  }

  return (
    <section aria-label="Favourites">
      <p
        ref={messageRef}
        tabIndex={-1}
        aria-live="polite"
        className={message ? 'mb-8 border-l-2 border-champagne bg-ivory px-4 py-3 text-sm' : 'sr-only'}
      >
        {message?.text}{' '}
        {message?.inBag && (
          <Link to="/cart" className="font-semibold text-burgundy underline-offset-4 hover:underline">
            View bag
          </Link>
        )}
      </p>

      {items.length === 0 ? (
        <div className="border border-line bg-ivory px-6 py-12 text-center">
          <p className="font-serif text-2xl">No favourites yet</p>
          <p className="mt-2 text-sm text-espresso-soft">Save the pieces you love and find them here later.</p>
          <Link to="/products" className="btn-primary mt-8">
            Discover the collections
          </Link>
        </div>
      ) : (
        <ul className={productGridClass}>
          {items.map((item) => (
            <li key={item.id} className="flex flex-col">
              <FavouriteCard item={item} onMove={handleMove} onRemove={handleRemove} />
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

interface FavouriteCardProps {
  item: WishlistItem
  onMove: (item: WishlistItem) => Promise<void>
  onRemove: (item: WishlistItem) => Promise<void>
}

function FavouriteCard({ item, onMove, onRemove }: FavouriteCardProps) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { product } = item
  const canBuy = item.is_active && product.in_stock

  /** On success the card disappears. */
  async function run(action: (item: WishlistItem) => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await action(item)
    } catch (problem) {
      const refused = problem instanceof ApiError && problem.status === 409
      setError(refused ? 'No more units can be added to your bag.' : 'Something went wrong. Please try again.')
      setBusy(false)
    }
  }

  return (
    <>
      <ProductCard product={product} unavailable={!item.is_active} heart={false} />
      <div className="mt-auto pt-4">
        <button
          type="button"
          disabled={busy || !canBuy}
          aria-label={canBuy ? `Move ${product.name} to bag` : undefined}
          onClick={() => void run(onMove)}
          className="btn-primary w-full px-2 text-xs sm:text-sm"
        >
          {canBuy ? 'Move to bag' : item.is_active ? 'Sold out' : 'Unavailable'}
        </button>
        <button
          type="button"
          disabled={busy}
          aria-label={`Remove ${product.name} from favourites`}
          onClick={() => void run(onRemove)}
          className="eyebrow mt-2 w-full py-2 hover:text-burgundy hover:underline"
        >
          Remove
        </button>
        {error && (
          <p role="alert" className="mt-1 text-xs text-burgundy">
            {error}
          </p>
        )}
      </div>
    </>
  )
}
