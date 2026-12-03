import { Link, useParams } from 'react-router'
import { ProductGrid } from '../components/catalog/ProductGrid'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useAsync } from '../hooks/useAsync'
import { getAllProducts, getCollection, getProduct } from '../services/catalogService'
import { isNotFound } from '../services/errors'
import type { CollectionListItem, ProductDetail } from '../types/catalog'

interface CollectionData {
  collection: CollectionListItem
  products: ProductDetail[]
}

/** The rituals are only in the product details. */
async function loadCollection(slug: string): Promise<CollectionData> {
  const collection = await getCollection(slug)
  const products = await getAllProducts({ collection: slug })
  return { collection, products: await Promise.all(products.map((product) => getProduct(product.slug))) }
}

/** A collection with its picture, story, ritual and products. */
export function CollectionPage() {
  const { slug = '' } = useParams()
  const data = useAsync(() => loadCollection(slug), [slug])

  if (data.status === 'loading') return <CollectionSkeleton />

  if (data.status === 'error') {
    return isNotFound(data.error) ? (
      <div className="page-container">
        <title>Collection not found — MAISON NOIR</title>
        <StatusMessage
          title="Collection not found"
          action={
            <Link to="/products" className="btn-primary">
              Back to the shop
            </Link>
          }
        >
          This collection does not exist or is no longer available.
        </StatusMessage>
      </div>
    ) : (
      <div className="page-container">
        <StatusMessage
          role="alert"
          title="We couldn't load this collection"
          action={
            <button type="button" className="btn-outline" onClick={data.retry}>
              Try again
            </button>
          }
        >
          Please check your connection and try again.
        </StatusMessage>
      </div>
    )
  }

  const { collection, products } = data.data

  return (
    <>
      <title>{`${collection.name} — MAISON NOIR`}</title>
      <CollectionHero collection={collection} />
      {collection.story && <Story text={collection.story} />}

      <section aria-labelledby="pieces-title" className={`page-container pb-12 sm:pb-16 ${collection.story ? 'pt-2' : 'pt-10'}`}>
        <h2 id="pieces-title" className="mb-6 text-3xl sm:text-4xl">
          The pieces
        </h2>
        {products.length > 0 ? (
          <ProductGrid products={products} />
        ) : (
          <p className="text-sm text-espresso-soft">This collection is being prepared. Please come back soon.</p>
        )}
      </section>

      <Ritual products={products} />
    </>
  )
}

/**
 * As on the homepage, a burgundy panel slides over the picture and fades into it.
 * Large screens: half of the screen, with the landscape picture on the left.
 * Smaller screens: the picture on top and the title under it.
 * Without a picture, the title is on plain burgundy.
 *
 * --hero: height of the hero; --picture: width of the picture (2:1, unless the
 * screen is too narrow); --fade: length of the faded edge.
 */
function CollectionHero({ collection }: { collection: CollectionListItem }) {
  const panel = collection.image
    ? 'burgundy-fade -mt-24 px-4 pt-32 pb-10 [--fade-direction:to_bottom] [--fade:6rem] motion-safe:animate-slide-in-right sm:-mt-32 sm:px-6 sm:pt-40 sm:[--fade:8rem] lg:mt-0 lg:ml-[calc(var(--picture)*0.6)] lg:py-10 lg:pr-12 lg:pl-[calc(var(--picture)*0.4)] lg:[--fade-direction:to_right] lg:[--fade:calc(var(--picture)*0.39)]'
    : 'page-container py-16'
  return (
    <section className="relative overflow-hidden border-b-3 border-champagne bg-burgundy lg:min-h-(--hero) lg:[--hero:max(50dvh,24rem)] lg:[--picture:min(calc(var(--hero)*2),64vw)]">
      {collection.image && (
        <img
          src={collection.image}
          alt={`The ${collection.name} collection`}
          fetchPriority="high"
          className="aspect-video w-full object-cover object-left lg:absolute lg:inset-y-0 lg:left-0 lg:aspect-auto lg:h-full lg:w-(--picture)"
        />
      )}
      <div className={`relative lg:flex lg:min-h-(--hero) lg:items-center ${panel}`}>
        <div className="max-w-lg min-w-0">
          <p className="text-sm font-semibold tracking-brand text-champagne uppercase motion-safe:animate-fade-up motion-safe:[animation-delay:700ms] sm:text-base">
            MAISON NOIR
          </p>
          <h1 className="mt-4 text-[2rem] leading-[1.08] break-words text-ivory motion-safe:animate-fade-up motion-safe:[animation-delay:900ms] sm:text-5xl xl:text-6xl">
            {collection.name}
          </h1>
          {collection.tagline && (
            <p
              lang="fr"
              className="mt-4 font-serif text-2xl text-champagne italic motion-safe:animate-fade-up motion-safe:[animation-delay:1100ms]"
            >
              {collection.tagline}
            </p>
          )}
          {collection.description && (
            <p className="mt-4 max-w-sm text-sm leading-relaxed text-taupe motion-safe:animate-fade-up motion-safe:[animation-delay:1300ms]">
              {collection.description}
            </p>
          )}
        </div>
      </div>
    </section>
  )
}

function Story({ text }: { text: string }) {
  return (
    <section
      aria-labelledby="story-title"
      className="page-container grid gap-4 py-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,3fr)] lg:gap-12"
    >
      <h2 id="story-title" className="text-3xl sm:text-4xl">
        The story
      </h2>
      <p className="max-w-4xl font-serif text-xl leading-relaxed whitespace-pre-line">{text}</p>
    </section>
  )
}

/** How to enjoy each piece; hidden when no product of the collection has a ritual. */
function Ritual({ products }: { products: ProductDetail[] }) {
  const rituals = products.filter((product) => product.ritual)
  if (rituals.length === 0) return null
  return (
    <section aria-labelledby="ritual-title" className="page-container pb-16 sm:pb-24">
      <div className="grid gap-8 border-t border-line pt-12 sm:pt-16 lg:grid-cols-[minmax(0,1fr)_minmax(0,3fr)] lg:gap-12">
        <h2 id="ritual-title" className="text-3xl sm:text-4xl">
          The ritual
        </h2>
        <ul className="max-w-4xl divide-y divide-line">
          {rituals.map((product) => (
            <li key={product.id} className="grid gap-2 py-6 first:pt-0 last:pb-0 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] sm:gap-8">
              <Link
                to={`/products/${product.slug}`}
                className="self-start py-1 text-sm text-burgundy underline-offset-4 hover:underline"
              >
                {product.name}
              </Link>
              <p className="font-serif text-xl leading-snug whitespace-pre-line">{product.ritual}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}

function CollectionSkeleton() {
  return (
    <div role="status" aria-label="Loading collection">
      <div aria-hidden="true" className="aspect-video bg-burgundy lg:aspect-auto lg:h-[max(50dvh,24rem)]" />
    </div>
  )
}
