import type { ProductSummary } from '../../types/catalog'
import { Stars } from './Stars'

/** Average rating and number of reviews of a product card; nothing without reviews. */
export function ProductRating({ product }: { product: ProductSummary }) {
  if (product.rating_average === null) return null

  return (
    <p className="flex flex-wrap items-center gap-x-2 text-xs text-espresso-soft">
      <Stars rating={product.rating_average} className="h-3.5" />
      <span>
        <span aria-hidden="true">{product.rating_average.toFixed(1)} </span>({product.review_count}
        <span className="sr-only">{product.review_count === 1 ? ' review' : ' reviews'}</span>)
      </span>
    </p>
  )
}
