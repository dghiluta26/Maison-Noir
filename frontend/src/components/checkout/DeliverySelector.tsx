import { useId } from 'react'
import type { DeliveryMethod } from '../../types/checkout'
import { formatPrice } from '../../utils/format'

interface DeliverySelectorProps {
  methods: DeliveryMethod[]
  selectedId: number | null
  onSelect: (id: number) => void
  disabled?: boolean
}

/**
 * Delivery step. Shows each method's regular cost; the cost that applies to this
 * order (e.g. free Standard delivery) comes from the server quote.
 */
export function DeliverySelector({ methods, selectedId, onSelect, disabled }: DeliverySelectorProps) {
  const name = useId()

  return (
    <fieldset disabled={disabled} className="space-y-3">
      <legend className="sr-only">Delivery method</legend>
      {methods.map((method) => (
        <label
          key={method.id}
          className={`flex cursor-pointer items-start gap-4 border bg-ivory p-4 sm:p-5 ${
            method.id === selectedId ? 'border-burgundy' : 'border-line hover:border-espresso'
          }`}
        >
          <input
            type="radio"
            name={name}
            checked={method.id === selectedId}
            onChange={() => onSelect(method.id)}
            className="mt-1 h-4 w-4 shrink-0 accent-burgundy"
          />
          <span className="min-w-0 flex-1 text-sm leading-relaxed">
            <span className="flex flex-wrap justify-between gap-x-4">
              <span className="font-semibold">{method.name}</span>
              <span>{formatPrice(method.cost)}</span>
            </span>
            <span className="block text-espresso-soft">
              {method.estimated_days_min}–{method.estimated_days_max} business days
            </span>
            {method.free_shipping_threshold !== null && (
              <span className="block text-espresso-soft">
                Free for orders from {formatPrice(method.free_shipping_threshold)}
              </span>
            )}
          </span>
        </label>
      ))}
    </fieldset>
  )
}
