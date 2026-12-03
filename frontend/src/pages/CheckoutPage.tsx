import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { AddressSelector } from '../components/checkout/AddressSelector'
import { DeliverySelector } from '../components/checkout/DeliverySelector'
import { PaymentForm } from '../components/checkout/PaymentForm'
import { FormAlert } from '../components/auth/AuthCard'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useAsync } from '../hooks/useAsync'
import { useCart } from '../hooks/useCart'
import { createAddress, getAddresses } from '../services/addressService'
import { createOrder, getDeliveryMethods, quoteCheckout } from '../services/checkoutService'
import { ApiError, isUnauthorized } from '../services/errors'
import type { Address, AddressPayload } from '../types/address'
import type { Cart } from '../types/cart'
import type { CheckoutQuote, DeliveryMethod, Order, OrderTotals } from '../types/checkout'
import { formatPrice } from '../utils/format'

/**
 * Checkout (protected by <RequireAuth>): address, delivery, review, payment.
 * It opens only when the customer's bag is loaded, so a guest bag is always
 * merged first. Every amount comes from the server.
 */
export function CheckoutPage() {
  const { status, cart, notices, reload } = useCart()
  const [order, setOrder] = useState<Order | null>(null)
  const [submitted, setSubmitted] = useState(false)

  function handleOrder(created: Order) {
    setOrder(created)
    window.scrollTo(0, 0)
  }

  function handleSubmitted() {
    setSubmitted(true)
    window.scrollTo(0, 0)
  }

  function handleChange() {
    setOrder(null)
    reload()
  }

  return (
    <div className="page-container py-12 sm:py-16">
      <title>Checkout — MAISON NOIR</title>

      <header className="mb-10 border-b border-line pb-8">
        <p className="eyebrow">Your order</p>
        <h1 className="mt-3 text-4xl sm:text-5xl">Checkout</h1>
      </header>

      {order && submitted ? (
        <PaymentSubmitted order={order} />
      ) : order ? (
        <PaymentStep order={order} onSubmitted={handleSubmitted} onChange={handleChange} />
      ) : cart ? (
        <>
          {notices.length > 0 && (
            <ul role="status" className="mb-8 space-y-1 border-l-2 border-champagne bg-ivory px-4 py-3 text-sm text-espresso-soft">
              {notices.map((notice) => (
                <li key={notice}>{notice}</li>
              ))}
            </ul>
          )}
          {cart.items.length === 0 ? (
            <StatusMessage
              title="Your bag is empty"
              action={
                <Link to="/products" className="btn-primary">
                  Discover the collection
                </Link>
              }
            >
              Add a product to your bag to check out.
            </StatusMessage>
          ) : (
            <CheckoutLoader cart={cart} onOrder={handleOrder} />
          )}
        </>
      ) : status === 'error' ? (
        <LoadError title="We couldn't load your bag" onRetry={reload} />
      ) : (
        <Loading />
      )}
    </div>
  )
}

interface CheckoutProps {
  cart: Cart
  onOrder: (order: Order) => void
}

function CheckoutLoader({ cart, onOrder }: CheckoutProps) {
  const options = useAsync(() => Promise.all([getAddresses(), getDeliveryMethods()]), [])

  if (options.status === 'loading') return <Loading />
  if (options.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(options.error)) return null
    return <LoadError title="We couldn't open the checkout" onRetry={options.retry} />
  }

  const [addresses, methods] = options.data
  return <CheckoutForm cart={cart} onOrder={onOrder} initialAddresses={addresses} methods={methods} />
}

interface CheckoutFormProps extends CheckoutProps {
  initialAddresses: Address[]
  methods: DeliveryMethod[]
}

function CheckoutForm({ cart, onOrder, initialAddresses, methods }: CheckoutFormProps) {
  const { reload } = useCart()
  const [addresses, setAddresses] = useState(initialAddresses)
  const [addressId, setAddressId] = useState<number | null>(
    () => (initialAddresses.find((address) => address.is_default) ?? initialAddresses[0])?.id ?? null,
  )
  const [methodId, setMethodId] = useState<number | null>(methods[0]?.id ?? null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Ask for new totals when the bag or the delivery method changes.
  const cartKey = cart.items.map((line) => `${line.product.id}:${line.quantity}:${line.unit_price}:${line.status}`).join()
  const quote = useAsync(() => (methodId === null ? Promise.resolve(null) : quoteCheckout(methodId)), [methodId, cartKey])

  async function handleCreateAddress(payload: AddressPayload) {
    const created = await createAddress(payload)
    try {
      setAddresses(await getAddresses())
    } catch {
      // The address was saved; show it even if the list could not be reloaded.
      setAddresses((current) => [...current, created])
    }
    setAddressId(created.id)
  }

  async function handlePlaceOrder() {
    if (addressId === null || methodId === null) return
    setSubmitting(true)
    setError(null)
    try {
      onOrder(await createOrder({ address_id: addressId, delivery_method_id: methodId }))
    } catch (err) {
      setError(orderError(err))
      if (err instanceof ApiError && err.status === 409) {
        reload()
        quote.retry()
      }
      setSubmitting(false)
    }
  }

  const ready = addressId !== null && quote.status === 'success' && quote.data !== null

  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] lg:gap-16">
      <div className="min-w-0 space-y-12">
        <Step number={1} title="Delivery address">
          <AddressSelector
            addresses={addresses}
            selectedId={addressId}
            onSelect={setAddressId}
            onCreate={handleCreateAddress}
            disabled={submitting}
          />
        </Step>

        <Step number={2} title="Delivery method">
          {methods.length > 0 ? (
            <DeliverySelector methods={methods} selectedId={methodId} onSelect={setMethodId} disabled={submitting} />
          ) : (
            <p className="text-sm text-espresso-soft">No delivery method is available at the moment.</p>
          )}
        </Step>
      </div>

      <aside aria-labelledby="review-heading" className="h-fit min-w-0 border border-line bg-ivory p-6 sm:p-8 lg:sticky lg:top-28">
        <p className="eyebrow">Step 3</p>
        <h2 id="review-heading" className="mt-2 text-2xl">
          Review your order
        </h2>

        {quote.status === 'loading' && (
          <p role="status" className="mt-6 text-sm text-espresso-soft">
            Calculating your total…
          </p>
        )}
        {quote.status === 'error' && <QuoteError error={quote.error} onRetry={quote.retry} />}
        {quote.status === 'success' && quote.data && <Totals quote={quote.data} />}

        {error && (
          <div className="mt-6">
            <FormAlert>{error}</FormAlert>
          </div>
        )}

        <button
          type="button"
          className="btn-primary mt-8 w-full"
          disabled={!ready || submitting}
          onClick={() => void handlePlaceOrder()}
        >
          {submitting ? 'Placing order…' : 'Continue to payment'}
        </button>
        <p className="mt-3 text-xs text-espresso-soft">
          {addressId === null ? 'Please add a delivery address to continue.' : 'You are not charged at this step.'}
        </p>
        <Link to="/cart" className="eyebrow mt-6 inline-block border-b border-espresso pb-1 hover:text-burgundy">
          Back to bag
        </Link>
      </aside>
    </div>
  )
}

function Step({ number, title, children }: { number: number; title: string; children: ReactNode }) {
  const headingId = `checkout-step-${number}`
  return (
    <section aria-labelledby={headingId}>
      <p className="eyebrow">Step {number}</p>
      <h2 id={headingId} className="mt-2 mb-6 text-3xl">
        {title}
      </h2>
      {children}
    </section>
  )
}

function Totals({ quote }: { quote: CheckoutQuote }) {
  return (
    <>
      <ul className="mt-6 space-y-3 border-b border-line pb-6 text-sm">
        {quote.items.map((line) => (
          <SummaryLine key={line.product.id} label={`${line.quantity} × ${line.product.name}`} total={line.line_total} />
        ))}
      </ul>
      <TotalsList totals={quote} deliveryName={quote.delivery_method.name} />
    </>
  )
}

function SummaryLine({ label, total }: { label: string; total: string }) {
  return (
    <li className="flex justify-between gap-4">
      <span className="min-w-0 break-words text-espresso-soft">{label}</span>
      <span className="shrink-0">{formatPrice(total)}</span>
    </li>
  )
}

function TotalsList({ totals, deliveryName }: { totals: OrderTotals; deliveryName: string }) {
  return (
    <dl className="mt-6 space-y-3 text-sm">
      <TotalRow label="Subtotal" value={formatPrice(totals.subtotal)} />
      {Number(totals.discount_total) > 0 && <TotalRow label="Discount" value={`−${formatPrice(totals.discount_total)}`} />}
      <TotalRow label={deliveryName} value={Number(totals.delivery_cost) === 0 ? 'Free' : formatPrice(totals.delivery_cost)} />
      <div className="flex justify-between gap-4 border-t border-line pt-4 text-base font-semibold">
        <dt>Total</dt>
        <dd>{formatPrice(totals.total)}</dd>
      </div>
    </dl>
  )
}

function TotalRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-4">
      <dt className="text-espresso-soft">{label}</dt>
      <dd className="shrink-0">{value}</dd>
    </div>
  )
}

function QuoteError({ error, onRetry }: { error: Error; onRetry: () => void }) {
  const conflict = error instanceof ApiError && error.status === 409
  return (
    <div role="alert" className="mt-6 text-sm text-burgundy">
      <p>{conflict ? error.message : "We couldn't calculate your total."}</p>
      {conflict ? (
        <Link to="/cart" className="btn-outline mt-4">
          Review your bag
        </Link>
      ) : (
        <button type="button" className="btn-outline mt-4" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  )
}

interface PaymentStepProps {
  order: Order
  onSubmitted: () => void
  onChange: () => void
}

/** The order is saved as New / Unpaid and waits for its payment. */
function PaymentStep({ order, onSubmitted, onChange }: PaymentStepProps) {
  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] lg:gap-16">
      <div className="min-w-0">
        <Step number={4} title="Payment">
          <div className="border border-line bg-ivory p-5 sm:p-8">
            <PaymentForm order={order} onSubmitted={onSubmitted} />
          </div>
        </Step>
      </div>

      <aside aria-labelledby="order-heading" className="h-fit min-w-0 border border-line bg-ivory p-6 sm:p-8 lg:sticky lg:top-28">
        <p className="eyebrow">Order</p>
        <h2 id="order-heading" className="mt-2 text-2xl break-words">
          {order.number}
        </h2>
        <ul className="mt-6 space-y-3 border-b border-line pb-6 text-sm">
          {order.items.map((item) => (
            <SummaryLine key={item.id} label={`${item.quantity} × ${item.product_name}`} total={item.line_total} />
          ))}
        </ul>
        <TotalsList totals={order} deliveryName={order.delivery_method_name} />
        <button
          type="button"
          className="eyebrow mt-6 inline-block border-b border-espresso pb-1 hover:text-burgundy"
          onClick={onChange}
        >
          Change address or delivery
        </button>
      </aside>
    </div>
  )
}

/** Stripe accepted the card; the server marks the order Paid when the webhook arrives (2.5). */
function PaymentSubmitted({ order }: { order: Order }) {
  return (
    <StatusMessage
      title="Thank you"
      action={
        <Link to="/account?tab=orders" className="btn-primary">
          View my orders
        </Link>
      }
    >
      <p>
        Your payment for order <span className="font-semibold text-espresso">{order.number}</span> was sent.
      </p>
      <p className="mt-2">The order will be shown as paid as soon as the payment is confirmed.</p>
    </StatusMessage>
  )
}

function LoadError({ title, onRetry }: { title: string; onRetry: () => void }) {
  return (
    <StatusMessage
      role="alert"
      title={title}
      action={
        <button type="button" className="btn-outline" onClick={onRetry}>
          Try again
        </button>
      }
    >
      Please check your connection and try again.
    </StatusMessage>
  )
}

function Loading() {
  return (
    <p role="status" className="py-20 text-center text-sm text-espresso-soft">
      Loading your checkout…
    </p>
  )
}

function orderError(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Something went wrong. Please try again.'
  // 400: the chosen address or delivery method is not available any more.
  const fieldMessage = Object.values(error.fieldErrors)[0]?.[0]
  return fieldMessage ?? error.message
}
