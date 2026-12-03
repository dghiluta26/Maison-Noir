import type { Availability, ProductOrdering, ProductQuery } from '../types/catalog'

export const AVAILABILITY_LABELS: Record<Availability, string> = {
  in_stock: 'In stock',
  out_of_stock: 'Out of stock',
}

export const ORDERING_LABELS: Record<ProductOrdering, string> = {
  '-created_at': 'Newest first',
  created_at: 'Oldest first',
  price: 'Price: low to high',
  '-price': 'Price: high to low',
}

export type CatalogueFilters = Required<Pick<ProductQuery, 'search' | 'category' | 'page'>> &
  Pick<ProductQuery, 'availability' | 'ordering'>

/** Filters in the URL of the shop. An unknown value is ignored, because the API refuses it. */
export function readFilters(params: URLSearchParams): CatalogueFilters {
  const page = Number(params.get('page'))
  return {
    search: (params.get('search') ?? '').trim(),
    category: params.get('category') ?? '',
    availability: knownValue(AVAILABILITY_LABELS, params.get('availability')),
    ordering: knownValue(ORDERING_LABELS, params.get('ordering')),
    page: Number.isInteger(page) && page >= 1 ? page : 1,
  }
}

/** The URL parameters with some of them changed (removed when empty), back on the first page. */
export function changeFilters(params: URLSearchParams, changes: Record<string, string>): URLSearchParams {
  const next = new URLSearchParams(params)
  for (const [name, value] of Object.entries({ ...changes, page: changes.page ?? '' })) {
    if (value) next.set(name, value)
    else next.delete(name)
  }
  return next
}

function knownValue<Value extends string>(labels: Record<Value, string>, value: string | null): Value | undefined {
  return value !== null && Object.hasOwn(labels, value) ? (value as Value) : undefined
}
