import { Link, useNavigate, useParams } from 'react-router'
import { PaymentStep } from '../components/checkout/PaymentStep'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useAsync } from '../hooks/useAsync'
import { isNotFound, isUnauthorized } from '../services/errors'
import { getOrder } from '../services/orderService'
import { NotFoundPage } from './NotFoundPage'

/** Pays an existing unpaid order, opened from the order history (protected by <RequireAuth>). */
export function PaymentPage() {
  const { number = '' } = useParams()
  const navigate = useNavigate()
  const order = useAsync(() => getOrder(number), [number])

  if (order.status === 'error') {
    if (isUnauthorized(order.error)) return null
    if (isNotFound(order.error)) return <NotFoundPage />
  }

  return (
    <div className="page-container py-12 sm:py-16">
      <title>Payment — MAISON NOIR</title>

      <header className="mb-10 border-b border-line pb-8">
        <p className="eyebrow">Your order</p>
        <h1 className="mt-3 text-4xl sm:text-5xl">Checkout</h1>
      </header>

      {order.status === 'loading' && (
        <p role="status" className="py-20 text-center text-sm text-espresso-soft">
          Loading your order…
        </p>
      )}
      {order.status === 'error' && (
        <StatusMessage
          role="alert"
          title="We couldn't load your order"
          action={
            <button type="button" className="btn-outline" onClick={order.retry}>
              Try again
            </button>
          }
        >
          Please check your connection and try again.
        </StatusMessage>
      )}
      {order.status === 'success' &&
        (order.data.status === 'new' && order.data.payment_status === 'unpaid' ? (
          <PaymentStep
            order={order.data}
            onSubmitted={() => navigate(`/checkout/confirmation/${order.data.number}`, { replace: true })}
          />
        ) : (
          <StatusMessage
            title="This order can no longer be paid"
            action={
              <Link to="/account?tab=orders" className="btn-primary">
                View my orders
              </Link>
            }
          >
            Order {order.data.number} is already paid or was cancelled.
          </StatusMessage>
        ))}
    </div>
  )
}
