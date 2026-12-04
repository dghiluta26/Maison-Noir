import { Link } from 'react-router'
import type { ProductSummary } from '../../types/catalog'
import { isLimitedEdition, isLowStock } from '../../utils/catalog'
import { formatPrice } from '../../utils/format'
import { ProductRating } from '../reviews/ProductRating'
import { FavouriteButton } from './FavouriteButton'
import { ProductImageFrame } from './ProductImageFrame'

interface ProductCardProps {
  product: ProductSummary
  /** No longer sold: the card has no link, because the product has no page. */
  unavailable?: boolean
  /** False where the card has its own buttons for favourites. */
  heart?: boolean
}

const badgeBase =
  'absolute top-2 left-2 max-w-[calc(100%-4rem)] px-1.5 py-1 text-[0.62rem] font-semibold tracking-[0.06em] uppercase sm:top-3 sm:left-3 sm:px-2.5 sm:text-[0.7rem] sm:tracking-[0.12em]'

/** One label per card, most important first. */
function ProductBadge({ product, unavailable }: ProductCardProps) {
  if (unavailable) {
    return <span className={`${badgeBase} bg-espresso text-ivory`}>No longer sold</span>
  }
  if (!product.in_stock) {
    return <span className={`${badgeBase} bg-espresso text-ivory`}>Sold out</span>
  }
  if (isLimitedEdition(product)) {
    return <span className={`${badgeBase} bg-burgundy text-ivory`}>Limited Edition</span>
  }
  if (isLowStock(product)) {
    return (
      <span className={`${badgeBase} border border-champagne bg-ivory text-espresso`}>
        Only {product.stock_quantity} left
      </span>
    )
  }
  return null
}

export function ProductCard({ product, unavailable = false, heart = true }: ProductCardProps) {
  const content = (
    <>
      <div className="relative">
        <ProductImageFrame
          image={product.primary_image}
          productName={product.name}
          className="transition-opacity duration-300 group-hover:opacity-90"
        />
        <ProductBadge product={product} unavailable={unavailable} />
      </div>

      <div className="mt-4 space-y-1">
        <p className="eyebrow">{product.category.name}</p>
        <h3 className="font-serif text-xl leading-snug transition-colors group-hover:text-burgundy">
          {product.name}
        </h3>
        {product.collection && (
          <p className="text-sm text-espresso-soft">{product.collection.name}</p>
        )}
        <p className="pt-1 text-sm font-semibold">{formatPrice(product.price)}</p>
        <ProductRating product={product} />
      </div>
    </>
  )

  return (
    <article className={unavailable ? undefined : 'group relative'}>
      {unavailable ? (
        content
      ) : (
        <Link to={`/products/${product.slug}`} className="block">
          {content}
        </Link>
      )}
      {/* Over the picture, but outside the link. */}
      {heart && !unavailable && (
        <div className="absolute top-2 right-2 flex flex-col items-end gap-2 sm:top-3 sm:right-3">
          <FavouriteButton product={product} onPicture />
        </div>
      )}
    </article>
  )
}
