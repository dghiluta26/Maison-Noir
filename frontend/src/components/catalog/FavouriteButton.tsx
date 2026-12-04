import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { useAuth } from '../../hooks/useAuth'
import { useFavourites } from '../../hooks/useFavourites'
import type { ProductSummary } from '../../types/catalog'
import { HeartIcon } from '../ui/HeartIcon'

interface FavouriteButtonProps {
  product: ProductSummary
  /** On a product picture: a light circle behind the heart. */
  onPicture?: boolean
}

/** Saves the product to the customer's favourites or removes it. Visitors sign in first and return to this page. */
export function FavouriteButton({ product, onPicture = false }: FavouriteButtonProps) {
  const { status: authStatus } = useAuth()
  const { status, items, add, remove } = useFavourites()
  const [pending, setPending] = useState(false)
  const [failed, setFailed] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()

  const saved = items.find((item) => item.product.id === product.id)
  // The heart changes at once, before the server answers.
  const filled = Boolean(saved) !== pending
  const action = filled ? 'Remove from favourites' : 'Add to favourites'

  async function handleClick() {
    if (authStatus !== 'authenticated') {
      navigate('/login', { state: { from: `${location.pathname}${location.search}` } })
      return
    }
    if (pending) return
    setPending(true)
    setFailed(false)
    try {
      await (saved ? remove(saved) : add(product.id))
    } catch {
      setFailed(true)
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <button
        type="button"
        disabled={status === 'loading'}
        aria-label={`${action}: ${product.name}`}
        onClick={() => void handleClick()}
        title={action}
        className={`flex items-center justify-center text-burgundy ${
          onPicture ? 'size-9 rounded-full bg-ivory/85 transition-colors hover:bg-ivory sm:size-10' : '-mr-2 size-11'
        }`}
      >
        <HeartIcon filled={filled} className={onPicture ? 'size-5' : 'size-7'} />
      </button>
      {failed && (
        <p role="alert" className="bg-ivory px-2 py-1 text-xs text-burgundy">
          Not saved. Please try again.
        </p>
      )}
    </>
  )
}
