import type { ProductSummary } from '../../types/catalog'
import { ProductCard } from './ProductCard'

/** The gift sets; nothing when there are none. */
export function LimitedEditions({ products }: { products: ProductSummary[] }) {
  if (products.length === 0) return null
  return (
    <section aria-labelledby="limited-title" className="bg-sand py-16 sm:py-24">
      <div className="page-container grid items-center gap-12 lg:grid-cols-[1fr_2fr]">
        <div>
          <p className="text-xs font-semibold tracking-[0.18em] text-burgundy uppercase">Strictly limited</p>
          <h2 id="limited-title" className="mt-3 text-3xl sm:text-4xl">
            Limited Editions
          </h2>
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-espresso-soft">
            Only two MAISON NOIR collections are offered as gift sets, each produced in very small numbers.
          </p>
        </div>
        <ul className="grid grid-cols-2 gap-x-4 gap-y-10 sm:gap-x-6">
          {products.map((product) => (
            <li key={product.id}>
              <ProductCard product={product} />
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
