import { Link } from 'react-router'
import { formatBani, type ProductSales } from '../../../utils/statistics'
import { ProductImageFrame } from '../../catalog/ProductImageFrame'

/** The products customers buy the most, with bars for the units sold. */
export function TopProducts({ products }: { products: ProductSales[] }) {
  const maximum = Math.max(1, ...products.map(({ quantity }) => quantity))
  return (
    <ol className="space-y-5">
      {products.map(({ sku, name, quantity, earned, product }) => (
        <li key={sku} className="flex items-center gap-4">
          <div className="w-12 shrink-0">
            <ProductImageFrame image={product?.image ?? null} productName={name} />
          </div>
          <div className="min-w-0 flex-1">
            <p className="font-serif text-lg leading-snug break-words">
              {product ? (
                <Link to={`/admin/products/${product.slug}`} className="hover:text-burgundy">
                  {name}
                </Link>
              ) : (
                name
              )}
            </p>
            <div aria-hidden="true" className="mt-1.5 h-2 bg-ivory-deep/50">
              <div className="h-full rounded-r bg-burgundy" style={{ width: `${(quantity / maximum) * 100}%` }} />
            </div>
            <p className="mt-1.5 flex flex-wrap justify-between gap-x-4 text-xs text-espresso-soft">
              <span>{quantity} sold</span>
              <span>{formatBani(earned)}</span>
            </p>
          </div>
        </li>
      ))}
    </ol>
  )
}
