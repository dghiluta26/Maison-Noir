import { Link } from 'react-router'
import { LimitedEditions } from '../components/catalog/LimitedEditions'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useAsync } from '../hooks/useAsync'
import { getAllProducts, getCollections } from '../services/catalogService'
import type { CollectionListItem } from '../types/catalog'
import { LIMITED_EDITION_CATEGORY_SLUG } from '../utils/catalog'

/** All the collections, and the limited editions. */
export function CollectionsPage() {
  const collections = useAsync(getCollections, [])
  const limited = useAsync(() => getAllProducts({ category: LIMITED_EDITION_CATEGORY_SLUG }), [])

  return (
    <>
      <title>The collections — MAISON NOIR</title>

      <header className="border-b-3 border-champagne bg-burgundy">
        <div className="page-container py-16 sm:py-20">
          <h1 className="text-4xl text-ivory sm:text-6xl">The collections</h1>
          <p className="mt-5 max-w-xl text-sm leading-relaxed text-taupe">
            Each one begins in a Parisian room, at a certain hour. It may become a fragrance, a candle, a diffuser or an
            object to keep.
          </p>
        </div>
      </header>

      <div className="page-container py-12 sm:py-16">
        {collections.status === 'loading' && <CollectionsSkeleton />}
        {collections.status === 'error' && (
          <StatusMessage
            role="alert"
            title="We couldn't load the collections"
            action={
              <button type="button" className="btn-outline" onClick={collections.retry}>
                Try again
              </button>
            }
          >
            Please check your connection and try again.
          </StatusMessage>
        )}
        {collections.status === 'success' &&
          (collections.data.length === 0 ? (
            <StatusMessage title="No collections yet">Please come back soon.</StatusMessage>
          ) : (
            <CollectionList collections={collections.data} />
          ))}
      </div>

      {/* Hidden when it cannot be loaded, so the page stays usable. */}
      {limited.status === 'success' && <LimitedEditions products={limited.data} />}
    </>
  )
}

/** Collections with a picture first; the others as small cards. */
function CollectionList({ collections }: { collections: CollectionListItem[] }) {
  const pictured = collections.filter((collection) => collection.image)
  const plain = collections.filter((collection) => !collection.image)

  return (
    <>
      {pictured.length > 0 && (
        <ul className="grid gap-x-8 gap-y-12 md:grid-cols-2 lg:gap-y-16">
          {pictured.map((collection) => (
            // An odd last one fills its row.
            <li key={collection.id} className="md:last:odd:col-span-2">
              <PictureCard collection={collection} />
            </li>
          ))}
        </ul>
      )}
      {plain.length > 0 && (
        <ul className={`grid gap-4 sm:grid-cols-2 sm:gap-8 ${pictured.length > 0 ? 'mt-12 lg:mt-16' : ''}`}>
          {plain.map((collection) => (
            <li key={collection.id}>
              <PlainCard collection={collection} />
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

function PictureCard({ collection }: { collection: CollectionListItem }) {
  return (
    <Link to={`/collections/${collection.slug}`} className="group block">
      <img
        src={collection.image ?? undefined}
        alt=""
        loading="lazy"
        className="aspect-video w-full bg-ivory-deep object-cover object-left transition-opacity duration-300 group-hover:opacity-90"
      />
      <h2 className="mt-4 text-2xl break-words transition-colors group-hover:text-burgundy sm:text-3xl">
        {collection.name}
      </h2>
      {collection.tagline && (
        <p lang="fr" className="mt-1 font-serif text-xl text-espresso-soft italic">
          {collection.tagline}
        </p>
      )}
      {collection.description && (
        <p className="mt-2 max-w-prose text-sm leading-relaxed text-espresso-soft">{collection.description}</p>
      )}
    </Link>
  )
}

function PlainCard({ collection }: { collection: CollectionListItem }) {
  return (
    <Link
      to={`/collections/${collection.slug}`}
      className="block h-full border-b-3 border-champagne bg-burgundy p-6 transition-colors hover:border-ivory sm:p-8"
    >
      <h2 className="text-2xl break-words text-ivory sm:text-3xl">{collection.name}</h2>
      {collection.tagline && (
        <p lang="fr" className="mt-1 font-serif text-xl text-champagne italic">
          {collection.tagline}
        </p>
      )}
      {collection.description && (
        <p className="mt-3 max-w-prose text-sm leading-relaxed text-taupe">{collection.description}</p>
      )}
    </Link>
  )
}

function CollectionsSkeleton() {
  return (
    <div role="status" aria-label="Loading collections">
      <div aria-hidden="true" className="grid animate-pulse gap-8 md:grid-cols-2">
        {[0, 1, 2, 3].map((index) => (
          <div key={index} className="aspect-video bg-ivory-deep" />
        ))}
      </div>
    </div>
  )
}
