import { Link } from 'react-router'
import type { TopProduct } from '../../../types/adminStatistics'
import { formatPrice } from '../../../utils/format'
import { ProductImageFrame } from '../../catalog/ProductImageFrame'

/** The products customers buy the most, with bars for the units sold. */
export function TopProducts({ products }: { products: TopProduct[] }) {
  const maximum = Math.max(1, ...products.map(({ units }) => units))
  return (
    <ol className="space-y-5">
      {products.map(({ sku, name, units, revenue, product }) => (
        <li key={sku} className="flex items-center gap-4">
          <div className="w-12 shrink-0">
            <ProductImageFrame image={product.primary_image} productName={name} />
          </div>
          <div className="min-w-0 flex-1">
            <p className="font-serif text-lg leading-snug break-words">
              <Link to={`/admin/products/${product.slug}`} className="hover:text-burgundy">
                {name}
              </Link>
            </p>
            <div aria-hidden="true" className="mt-1.5 h-2 bg-ivory-deep/50">
              <div className="h-full rounded-r bg-burgundy" style={{ width: `${(units / maximum) * 100}%` }} />
            </div>
            <p className="mt-1.5 flex flex-wrap justify-between gap-x-4 text-xs text-espresso-soft">
              <span>{units} sold</span>
              <span>{formatPrice(revenue)}</span>
            </p>
          </div>
        </li>
      ))}
    </ol>
  )
}
