import { useAsync } from '../../hooks/useAsync'
import { getRecommendations } from '../../services/catalogService'
import { ProductCard } from './ProductCard'

/** Similar products; hidden when there are none or they cannot be loaded, so the product page stays usable. */
export function Recommendations({ slug }: { slug: string }) {
  const products = useAsync(() => getRecommendations(slug), [slug])
  if (products.status !== 'success' || products.data.length === 0) return null

  return (
    <section aria-labelledby="recommendations-title" className="mt-16 border-t border-line pt-12 sm:mt-24 sm:pt-16">
      <h2 id="recommendations-title" className="text-3xl sm:text-4xl">
        You may also like
      </h2>
      <ul className="mt-8 grid grid-cols-2 gap-x-4 gap-y-10 sm:gap-x-6 lg:grid-cols-4">
        {products.data.map((product) => (
          <li key={product.id}>
            <ProductCard product={product} />
          </li>
        ))}
      </ul>
    </section>
  )
}
