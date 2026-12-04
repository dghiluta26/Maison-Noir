import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { AddressSelector } from '../components/checkout/AddressSelector'
import { DeliverySelector } from '../components/checkout/DeliverySelector'
import { CheckoutStep, SummaryLine, TotalsList } from '../components/checkout/CheckoutParts'
import { DiscountField } from '../components/checkout/DiscountField'
import { PaymentStep } from '../components/checkout/PaymentStep'
import { FormAlert } from '../components/auth/AuthCard'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useAsync } from '../hooks/useAsync'
import { useCart } from '../hooks/useCart'
import { createAddress, getAddresses } from '../services/addressService'
import { createOrder, getDeliveryMethods, quoteCheckout } from '../services/checkoutService'
import { ApiError, isUnauthorized } from '../services/errors'
import type { Address, AddressPayload } from '../types/address'
import type { Cart } from '../types/cart'
import type { CheckoutQuote, DeliveryMethod, Order } from '../types/checkout'
import { discountError } from '../utils/discounts'

/**
 * Checkout (protected by <RequireAuth>): address, delivery, review, payment.
 * It opens only when the customer's bag is loaded, so a guest bag is always
 * merged first. Every amount comes from the server.
 */
export function CheckoutPage() {
  const { status, cart, notices, reload } = useCart()
  const [order, setOrder] = useState<Order | null>(null)
  // Kept here, so it is still applied after coming back from the payment step.
  const [discountCode, setDiscountCode] = useState('')
  const navigate = useNavigate()

  function handleOrder(created: Order) {
    setOrder(created)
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

      {order ? (
        <PaymentStep
          order={order}
          onSubmitted={() => navigate(`/checkout/confirmation/${order.number}`, { replace: true })}
          onChange={handleChange}
        />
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
            <CheckoutLoader
              cart={cart}
              discountCode={discountCode}
              onDiscountCode={setDiscountCode}
              onOrder={handleOrder}
            />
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
  discountCode: string
  onDiscountCode: (code: string) => void
  onOrder: (order: Order) => void
}

function CheckoutLoader(props: CheckoutProps) {
  const options = useAsync(() => Promise.all([getAddresses(), getDeliveryMethods()]), [])

  if (options.status === 'loading') return <Loading />
  if (options.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(options.error)) return null
    return <LoadError title="We couldn't open the checkout" onRetry={options.retry} />
  }

  const [addresses, methods] = options.data
  return <CheckoutForm {...props} initialAddresses={addresses} methods={methods} />
}

interface CheckoutFormProps extends CheckoutProps {
  initialAddresses: Address[]
  methods: DeliveryMethod[]
}

function CheckoutForm(props: CheckoutFormProps) {
  const { cart, discountCode, onDiscountCode, onOrder, initialAddresses, methods } = props
  const { reload } = useCart()
  const [addresses, setAddresses] = useState(initialAddresses)
  const [addressId, setAddressId] = useState<number | null>(
    () => (initialAddresses.find((address) => address.is_default) ?? initialAddresses[0])?.id ?? null,
  )
  const [methodId, setMethodId] = useState<number | null>(methods[0]?.id ?? null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [codeDraft, setCodeDraft] = useState(discountCode)
  const [codeError, setCodeError] = useState<string | null>(null)

  // Ask for new totals when the bag, the delivery method or the discount code changes.
  const cartKey = cart.items.map((line) => `${line.product.id}:${line.quantity}:${line.unit_price}:${line.status}`).join()
  const quote = useAsync(
    () => (methodId === null ? Promise.resolve(null) : quoteWithCode(methodId, discountCode)),
    [methodId, cartKey, discountCode],
  )
  const totals = quote.status === 'success' ? quote.data : null
  const appliedCode = totals?.quote.discount_code ?? ''

  function handleApplyCode() {
    setCodeError(null)
    setError(null)
    const code = codeDraft.trim()
    if (code === discountCode) quote.retry()
    else onDiscountCode(code)
  }

  function handleCodeDraft(draft: string) {
    setCodeDraft(draft)
    setCodeError(null)
    // A refused code is not tried again by itself.
    if (totals?.refusal) onDiscountCode('')
  }

  function handleRemoveCode() {
    setError(null)
    setCodeDraft('')
    onDiscountCode('')
  }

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
    if (!appliedCode && codeDraft.trim()) {
      setCodeError('Apply this code, or clear the field, before you continue.')
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      onOrder(await createOrder({ address_id: addressId, delivery_method_id: methodId, discount_code: appliedCode }))
    } catch (err) {
      if (appliedCode && discountError(err)) {
        setError('Your discount code was removed. Please check the new total.')
        quote.retry()
        setSubmitting(false)
        return
      }
      setError(orderError(err))
      if (err instanceof ApiError && err.status === 409) {
        reload()
        quote.retry()
      }
      setSubmitting(false)
    }
  }

  const ready = addressId !== null && totals !== null

  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] lg:gap-16">
      <div className="min-w-0 space-y-12">
        <CheckoutStep number={1} title="Delivery address">
          <AddressSelector
            addresses={addresses}
            selectedId={addressId}
            onSelect={setAddressId}
            onCreate={handleCreateAddress}
            disabled={submitting}
          />
        </CheckoutStep>

        <CheckoutStep number={2} title="Delivery method">
          {methods.length > 0 ? (
            <DeliverySelector methods={methods} selectedId={methodId} onSelect={setMethodId} disabled={submitting} />
          ) : (
            <p className="text-sm text-espresso-soft">No delivery method is available at the moment.</p>
          )}
        </CheckoutStep>
      </div>

      <aside aria-labelledby="review-heading" className="h-fit min-w-0 border border-line bg-ivory p-6 sm:p-8 lg:sticky lg:top-28">
        <p className="eyebrow">Step 3</p>
        <h2 id="review-heading" className="mt-2 text-2xl">
          Review your order
        </h2>

        <DiscountField
          draft={codeDraft}
          onDraftChange={handleCodeDraft}
          applied={totals ? appliedCode : discountCode}
          error={codeError ?? totals?.refusal ?? null}
          busy={quote.status === 'loading'}
          disabled={submitting}
          onApply={handleApplyCode}
          onRemove={handleRemoveCode}
        />

        {quote.status === 'loading' && (
          <p role="status" className="mt-6 text-sm text-espresso-soft">
            Calculating your total…
          </p>
        )}
        {quote.status === 'error' && <QuoteError error={quote.error} onRetry={quote.retry} />}
        {totals && <Totals quote={totals.quote} />}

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
        <Link to="/cart" className="eyebrow mt-6 inline-block border-b border-espresso py-1 hover:text-burgundy">
          Back to bag
        </Link>
      </aside>
    </div>
  )
}

interface CheckoutTotals {
  quote: CheckoutQuote
  /** Why the discount code was refused; the totals are then without it. */
  refusal: string | null
}

async function quoteWithCode(methodId: number, code: string): Promise<CheckoutTotals> {
  try {
    return { quote: await quoteCheckout(methodId, code), refusal: null }
  } catch (error) {
    const refusal = code ? discountError(error) : null
    if (refusal === null) throw error
    return { quote: await quoteCheckout(methodId, ''), refusal }
  }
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
