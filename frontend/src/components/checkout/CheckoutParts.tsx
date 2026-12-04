import type { ReactNode } from 'react'
import type { OrderTotals } from '../../types/checkout'
import { formatPrice } from '../../utils/format'

/** Numbered section of the checkout. */
export function CheckoutStep({ number, title, children }: { number: number; title: string; children: ReactNode }) {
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

export function SummaryLine({ label, total }: { label: string; total: string }) {
  return (
    <li className="flex justify-between gap-4">
      <span className="min-w-0 break-words text-espresso-soft">{label}</span>
      <span className="shrink-0">{formatPrice(total)}</span>
    </li>
  )
}

/** "Discount (NOIR10)" */
function discountLabel(totals: OrderTotals): string {
  return totals.discount_code ? `Discount (${totals.discount_code})` : 'Discount'
}

export function TotalsList({ totals, deliveryName }: { totals: OrderTotals; deliveryName: string }) {
  return (
    <dl className="mt-6 space-y-3 text-sm">
      <TotalRow label="Subtotal" value={formatPrice(totals.subtotal)} />
      {Number(totals.discount_total) > 0 && (
        <TotalRow label={discountLabel(totals)} value={`−${formatPrice(totals.discount_total)}`} />
      )}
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
      <dt className="min-w-0 break-words text-espresso-soft">{label}</dt>
      <dd className="shrink-0">{value}</dd>
    </div>
  )
}
