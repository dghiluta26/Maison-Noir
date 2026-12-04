import type { Order } from '../../types/checkout'
import { CheckoutStep, SummaryLine, TotalsList } from './CheckoutParts'
import { PaymentForm } from './PaymentForm'

interface PaymentStepProps {
  order: Order
  onSubmitted: () => void
  /** Goes back to address, delivery and discount; left out when paying an existing order. */
  onChange?: () => void
}

/** The order is saved as New / Unpaid and waits for its payment. */
export function PaymentStep({ order, onSubmitted, onChange }: PaymentStepProps) {
  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] lg:gap-16">
      <div className="min-w-0">
        <CheckoutStep number={4} title="Payment">
          <div className="border border-line bg-ivory p-5 sm:p-8">
            <PaymentForm order={order} onSubmitted={onSubmitted} />
          </div>
        </CheckoutStep>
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
        {onChange && (
          <button
            type="button"
            className="eyebrow mt-6 inline-block border-b border-espresso pb-1 hover:text-burgundy"
            onClick={onChange}
          >
            Change address, delivery or discount
          </button>
        )}
      </aside>
    </div>
  )
}
