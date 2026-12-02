import { useState } from 'react'
import { Link } from 'react-router'
import { ProductImageFrame } from '../components/catalog/ProductImageFrame'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useCart } from '../hooks/useCart'
import type { Cart, CartLine } from '../types/cart'
import { formatPrice } from '../utils/format'

/** Largest quantity offered in a line's selector (the server checks the real stock). */
const MAX_SELECTABLE = 10

/**
 * Shopping bag (public). Guests and customers see the same page; every price
 * and total shown here comes from the server (see CartProvider).
 */
export function CartPage() {
  const { status, cart, notices, dismissNotices, reload } = useCart()

  return (
    <div className="page-container py-12 sm:py-16">
      <title>Shopping bag — MAISON NOIR</title>

      <header className="mb-10 border-b border-line pb-8">
        <p className="eyebrow">Your selection</p>
        <h1 className="mt-3 text-4xl sm:text-5xl">Shopping bag</h1>
        {cart && cart.item_count > 0 && (
          <p className="mt-3 text-sm text-espresso-soft">
            {cart.item_count} {cart.item_count === 1 ? 'item' : 'items'}
          </p>
        )}
      </header>

      {notices.length > 0 && (
        <div role="status" className="mb-8 flex items-start justify-between gap-4 border-l-2 border-champagne bg-ivory px-4 py-3 text-sm">
          <ul className="space-y-1 text-espresso-soft">
            {notices.map((notice) => (
              <li key={notice}>{notice}</li>
            ))}
          </ul>
          <button type="button" onClick={dismissNotices} className="eyebrow shrink-0 hover:text-burgundy">
            Dismiss
          </button>
        </div>
      )}

      {status === 'loading' && !cart && <CartSkeleton />}

      {status === 'error' && (
        <StatusMessage
          role="alert"
          title="We couldn't load your bag"
          action={
            <button type="button" className="btn-outline" onClick={reload}>
              Try again
            </button>
          }
        >
          Please check your connection and try again.
        </StatusMessage>
      )}

      {cart && cart.items.length === 0 && status !== 'error' && (
        <StatusMessage
          title="Your bag is empty"
          action={
            <Link to="/products" className="btn-primary">
              Discover the collection
            </Link>
          }
        >
          Pieces you add to your bag will appear here.
        </StatusMessage>
      )}

      {cart && cart.items.length > 0 && (
        <div className="grid gap-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] lg:gap-16">
          <section aria-label="Products in your bag">
            <ul className="divide-y divide-line border-y border-line">
              {cart.items.map((line) => (
                <CartLineRow key={line.product.id} line={line} busy={status === 'loading'} />
              ))}
            </ul>
            <Link to="/products" className="eyebrow mt-6 inline-block border-b border-espresso pb-1 hover:text-burgundy">
              Continue shopping
            </Link>
          </section>

          <CartSummary cart={cart} />
        </div>
      )}
    </div>
  )
}

function CartLineRow({ line, busy }: { line: CartLine; busy: boolean }) {
  const { setQuantity, removeItem } = useCart()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const unavailable = line.status === 'unavailable'
  const productLink = `/products/${line.product.slug}`

  // Offer up to the available stock, but always include the current quantity.
  const options = Math.max(line.quantity, Math.min(MAX_SELECTABLE, line.available))

  async function run(action: () => Promise<void>) {
    setPending(true)
    setError(null)
    try {
      await action()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong. Please try again.')
    } finally {
      setPending(false)
    }
  }

  return (
    <li className="grid grid-cols-[5.5rem_minmax(0,1fr)] gap-4 py-6 sm:grid-cols-[7rem_minmax(0,1fr)] sm:gap-6">
      <Link to={productLink} tabIndex={-1} aria-hidden="true" className={unavailable ? 'opacity-50' : ''}>
        <ProductImageFrame image={line.product.primary_image} productName={line.product.name} />
      </Link>

      <div className="flex min-w-0 flex-col gap-3">
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
          <div className="min-w-0">
            <p className="eyebrow">{line.product.category.name}</p>
            <h2 className="mt-1 font-serif text-xl leading-snug">
              <Link to={productLink} className="hover:text-burgundy">
                {line.product.name}
              </Link>
            </h2>
            <p className="mt-1 text-sm text-espresso-soft">{formatPrice(line.unit_price)} each</p>
          </div>
          <p className="text-sm font-semibold">{formatPrice(line.line_total)}</p>
        </div>

        {line.status === 'insufficient_stock' && (
          <p className="text-sm text-burgundy">
            {line.available === 0
              ? 'This product is now out of stock. Please remove it to continue.'
              : `Only ${line.available} available. Please reduce the quantity to continue.`}
          </p>
        )}
        {unavailable && (
          <p className="text-sm text-burgundy">This product is no longer available. Please remove it to continue.</p>
        )}

        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          {!unavailable && (
            <label className="flex items-center gap-3 text-sm">
              <span className="eyebrow">Qty</span>
              <select
                value={line.quantity}
                disabled={pending || busy}
                onChange={(event) => void run(() => setQuantity(line, Number(event.target.value)))}
                aria-label={`Quantity of ${line.product.name}`}
                className="h-10 border border-line bg-ivory px-3 text-sm focus:border-espresso disabled:opacity-50"
              >
                {Array.from({ length: options }, (_, i) => i + 1).map((n) => (
                  <option key={n} value={n} disabled={n > line.available}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button
            type="button"
            disabled={pending || busy}
            onClick={() => void run(() => removeItem(line))}
            className="eyebrow border-b border-transparent pb-0.5 hover:border-burgundy hover:text-burgundy disabled:opacity-50"
          >
            Remove<span className="sr-only"> {line.product.name}</span>
          </button>
          {pending && <span className="text-xs text-espresso-soft">Updating…</span>}
        </div>

        {error && (
          <p role="alert" className="text-sm text-burgundy">
            {error}
          </p>
        )}
      </div>
    </li>
  )
}

function CartSummary({ cart }: { cart: Cart }) {
  return (
    <aside aria-labelledby="summary-heading" className="h-fit border border-line bg-ivory p-6 sm:p-8 lg:sticky lg:top-28">
      <h2 id="summary-heading" className="text-2xl">
        Order summary
      </h2>

      <dl className="mt-6 space-y-3 text-sm">
        <div className="flex justify-between gap-4">
          <dt className="text-espresso-soft">Subtotal</dt>
          <dd className="font-semibold">{formatPrice(cart.subtotal)}</dd>
        </div>
        <div className="flex justify-between gap-4">
          <dt className="text-espresso-soft">Delivery</dt>
          <dd className="text-right text-espresso-soft">Calculated at checkout</dd>
        </div>
      </dl>

      {cart.can_checkout ? (
        <Link to="/checkout" className="btn-primary mt-8 w-full">
          Proceed to checkout
        </Link>
      ) : (
        <button type="button" className="btn-primary mt-8 w-full" disabled>
          Proceed to checkout
        </button>
      )}
      <p className="mt-3 text-xs text-espresso-soft">
        {cart.can_checkout
          ? 'Delivery is calculated in the next step.'
          : 'Please adjust the highlighted products before checking out.'}
      </p>
    </aside>
  )
}

function CartSkeleton() {
  return (
    <div role="status" aria-label="Loading your bag" className="grid gap-10 lg:grid-cols-[2fr_1fr] lg:gap-16">
      <div aria-hidden="true" className="animate-pulse space-y-6">
        {[0, 1].map((i) => (
          <div key={i} className="flex gap-6">
            <div className="aspect-[4/5] w-28 bg-ivory-deep" />
            <div className="flex-1 space-y-3 pt-2">
              <div className="h-3 w-1/4 bg-ivory-deep" />
              <div className="h-5 w-1/2 bg-ivory-deep" />
              <div className="h-4 w-1/5 bg-ivory-deep" />
            </div>
          </div>
        ))}
      </div>
      <div aria-hidden="true" className="h-56 animate-pulse bg-ivory-deep" />
    </div>
  )
}
