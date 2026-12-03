import { useState, type ChangeEvent } from 'react'
import { useAsync } from '../../hooks/useAsync'
import { getPriceBounds } from '../../services/catalogService'
import {
  AVAILABILITY_LABELS,
  ORDERING_LABELS,
  PRICE_STEP,
  type CatalogueFilters,
} from '../../utils/catalogueFilters'
import { SelectField } from '../ui/SelectField'
import { PriceRange } from './PriceRange'

interface FilterPanelProps {
  filters: CatalogueFilters
  /** Number of filters and sorting in use. */
  activeCount: number
  /** New values by URL parameter; "" removes one. */
  onChange: (changes: Record<string, string>) => void
}

/** Availability, sorting and price. On phones, a button opens and closes it. */
export function FilterPanel({ filters, activeCount, onChange }: FilterPanelProps) {
  const [open, setOpen] = useState(false)
  const prices = useAsync(getPriceBounds, [])
  const bounds = prices.status === 'success' ? prices.data : null

  function handleSelect({ target }: ChangeEvent<HTMLSelectElement>) {
    onChange({ [target.name]: target.value })
  }

  return (
    <>
      <button
        type="button"
        aria-expanded={open}
        aria-controls="catalogue-filters"
        onClick={() => setOpen(!open)}
        className="btn-outline mt-4 w-full sm:hidden"
      >
        Filter and sort{activeCount > 0 && ` (${activeCount})`}
      </button>

      <div
        id="catalogue-filters"
        className={`mt-6 gap-x-8 gap-y-4 sm:grid sm:grid-cols-2 lg:grid-cols-3 ${open ? 'grid' : 'hidden'}`}
      >
        <SelectField label="Availability" name="availability" value={filters.availability ?? ''} onChange={handleSelect}>
          <option value="">All products</option>
          {Object.entries(AVAILABILITY_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
        <SelectField label="Sort by" name="ordering" value={filters.ordering ?? ''} onChange={handleSelect}>
          <option value="">Default order</option>
          {Object.entries(ORDERING_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
        {bounds && bounds.min < bounds.max && (
          <PriceRange
            min={Math.floor(bounds.min / PRICE_STEP) * PRICE_STEP}
            max={Math.ceil(bounds.max / PRICE_STEP) * PRICE_STEP}
            step={PRICE_STEP}
            from={filters.min_price}
            to={filters.max_price}
            onChange={(from, to) => onChange({ min_price: String(from ?? ''), max_price: String(to ?? '') })}
          />
        )}
      </div>
    </>
  )
}
