import { useId, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useCart } from '../../hooks/useCart'
import { MAX_LINE_QUANTITY } from '../../services/cartService'
import type { ProductSummary } from '../../types/catalog'

/** Largest quantity offered in the selector; the server still checks the real stock. */
const MAX_SELECTABLE = 10

type Feedback = { kind: 'added'; quantity: number } | { kind: 'error'; message: string } | null

/** Quantity selector and "Add to bag" button for one product. */
export function AddToBag({ product }: { product: ProductSummary }) {
  const { status, cart, addItem } = useCart()
  const [quantity, setQuantity] = useState(1)
  const [submitting, setSubmitting] = useState(false)
  const [feedback, setFeedback] = useState<Feedback>(null)
  const selectId = useId()

  const inBag = cart?.items.find((line) => line.product.id === product.id)?.quantity ?? 0
  const maxSelectable = Math.max(1, Math.min(MAX_SELECTABLE, product.stock_quantity, MAX_LINE_QUANTITY - inBag))

  if (!product.in_stock) {
    return (
      <div className="mt-8">
        <button type="button" className="btn-primary w-full sm:w-auto" disabled>
          Sold out
        </button>
      </div>
    )
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setFeedback(null)
    try {
      await addItem(product.id, quantity)
      setFeedback({ kind: 'added', quantity })
      setQuantity(1)
    } catch (error) {
      setFeedback({
        kind: 'error',
        message: error instanceof Error ? error.message : 'Something went wrong. Please try again.',
      })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="mt-8">
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label htmlFor={selectId} className="eyebrow">
            Quantity
          </label>
          <select
            id={selectId}
            value={quantity}
            onChange={(event) => setQuantity(Number(event.target.value))}
            className="mt-2 block h-12 border border-line bg-ivory px-4 text-sm focus:border-espresso"
          >
            {Array.from({ length: maxSelectable }, (_, i) => i + 1).map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </div>
        <button type="submit" className="btn-primary h-12 flex-1 sm:flex-none" disabled={submitting || status === 'loading'}>
          {submitting ? 'Adding…' : 'Add to bag'}
        </button>
      </div>

      <div aria-live="polite" className="mt-3 min-h-5 text-sm">
        {feedback?.kind === 'added' && (
          <p className="text-espresso-soft">
            {feedback.quantity === 1 ? 'Added to your bag.' : `${feedback.quantity} added to your bag.`}{' '}
            <Link to="/cart" className="font-semibold text-burgundy underline-offset-4 hover:underline">
              View bag
            </Link>
          </p>
        )}
        {feedback?.kind === 'error' && (
          <p role="alert" className="text-burgundy">
            {feedback.message}
          </p>
        )}
        {!feedback && inBag > 0 && <p className="text-espresso-soft">{inBag} already in your bag.</p>}
      </div>
    </form>
  )
}
