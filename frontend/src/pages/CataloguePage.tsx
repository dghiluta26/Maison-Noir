import type { ChangeEvent, FormEvent } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router'
import { CategoryNav } from '../components/catalog/CategoryNav'
import { Pagination } from '../components/catalog/Pagination'
import { PriceRange } from '../components/catalog/PriceRange'
import { ProductGrid, ProductGridSkeleton } from '../components/catalog/ProductGrid'
import { SelectField } from '../components/ui/SelectField'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useAsync } from '../hooks/useAsync'
import { CATALOGUE_PAGE_SIZE, getCategories, getPriceBounds, getProducts } from '../services/catalogService'
import { isNotFound } from '../services/errors'
import { AVAILABILITY_LABELS, changeFilters, ORDERING_LABELS, PRICE_STEP, readFilters } from '../utils/catalogueFilters'

/** Shop page; old links to a collection open the page of that collection. */
export function CataloguePage() {
  const collection = useSearchParams()[0].get('collection')
  return collection ? <Navigate to={`/collections/${encodeURIComponent(collection)}`} replace /> : <Catalogue />
}

/**
 * List of products. All state lives in the URL, so results can be shared, refreshed
 * and navigated with Back / Forward:
 *   ?search=  ?category=<slug>  ?min_price=  ?max_price=
 *   ?availability=  ?ordering=  ?page=
 */
function Catalogue() {
  const [searchParams, setSearchParams] = useSearchParams()
  const filters = readFilters(searchParams)
  const { search, category, min_price, max_price, availability, ordering, page } = filters
  const filtered = [min_price, max_price, availability].some((value) => value !== undefined)

  const products = useAsync(
    () => getProducts(filters),
    [search, category, min_price, max_price, availability, ordering, page],
  )
  // Without them, the page still works: no category links and the title "All products".
  const prices = useAsync(getPriceBounds, [])
  const list = useAsync(getCategories, [])
  const categories = list.status === 'success' ? list.data : []
  const selection = categories.find((item) => item.slug === category)

  function filterLink(changes: Record<string, string>) {
    return { search: changeFilters(searchParams, changes).toString() }
  }

  /** Page 1 is left out of the URL. */
  function pageLink(target: number) {
    return filterLink({ page: target > 1 ? String(target) : '' })
  }

  function applySearch(term: string) {
    setSearchParams(changeFilters(searchParams, { search: term }))
  }

  function applyPrice(from: number | undefined, to: number | undefined) {
    setSearchParams(
      changeFilters(searchParams, { min_price: String(from ?? ''), max_price: String(to ?? '') }),
      // Moving the points again does not fill the history with every price.
      { preventScrollReset: true, replace: min_price !== undefined || max_price !== undefined },
    )
  }

  function handleSelect({ target }: ChangeEvent<HTMLSelectElement>) {
    setSearchParams(changeFilters(searchParams, { [target.name]: target.value }), { preventScrollReset: true })
  }

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const term = new FormData(event.currentTarget).get('search')
    applySearch(typeof term === 'string' ? term.trim() : '')
  }

  const totalPages = products.status === 'success' ? Math.ceil(products.data.count / CATALOGUE_PAGE_SIZE) : 0
  const title = search ? `Results for “${search}”` : (selection?.name ?? 'All products')

  return (
    <div className="page-container py-12 sm:py-16">
      <title>{`${selection?.name ?? 'Shop'} — MAISON NOIR`}</title>

      <header className="mb-10 border-b border-line pb-8 sm:mb-14">
        <p className="eyebrow">{selection ? 'Category' : 'The collection'}</p>
        <h1 className="mt-3 text-4xl break-words sm:text-5xl">{title}</h1>
        {selection?.description && !search && (
          <p className="mt-3 max-w-2xl text-sm leading-relaxed text-espresso-soft">{selection.description}</p>
        )}

        {categories.length > 0 && <CategoryNav categories={categories} current={category} categoryLink={(slug) => filterLink({ category: slug })} />}

        <div className="mt-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <form role="search" onSubmit={handleSearch} className="flex w-full max-w-md">
            <label htmlFor="catalogue-search" className="sr-only">
              Search products
            </label>
            <input
              // Re-created when the URL changes, so Back / Forward update the box.
              key={search}
              id="catalogue-search"
              name="search"
              type="search"
              defaultValue={search}
              placeholder="Search by name, scent or collection"
              autoComplete="off"
              className="min-w-0 flex-1 border border-r-0 border-line bg-ivory px-4 py-3 text-sm text-espresso placeholder:text-espresso-soft focus:border-espresso"
            />
            <button type="submit" className="btn-primary px-5">
              Search
            </button>
          </form>

          {products.status === 'success' && (
            <p className="text-sm text-espresso-soft" aria-live="polite">
              {products.data.count} {products.data.count === 1 ? 'product' : 'products'}
              {totalPages > 1 && ` · Page ${page} of ${totalPages}`}
            </p>
          )}
        </div>

        <div className="mt-6 grid gap-x-6 gap-y-4 sm:grid-cols-2 lg:max-w-4xl lg:grid-cols-3">
          <SelectField label="Availability" name="availability" value={availability ?? ''} onChange={handleSelect}>
            <option value="">All products</option>
            {Object.entries(AVAILABILITY_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
          <SelectField label="Sort by" name="ordering" value={ordering ?? ''} onChange={handleSelect}>
            <option value="">Default order</option>
            {Object.entries(ORDERING_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
          {prices.status === 'success' && prices.data && prices.data.min < prices.data.max && (
            <PriceRange
              min={Math.floor(prices.data.min / PRICE_STEP) * PRICE_STEP}
              max={Math.ceil(prices.data.max / PRICE_STEP) * PRICE_STEP}
              step={PRICE_STEP}
              from={min_price}
              to={max_price}
              onChange={applyPrice}
            />
          )}
        </div>

        {(search || category || filtered || ordering) && (
          <p className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-xs">
            {search && (
              <button type="button" onClick={() => applySearch('')} className="eyebrow py-1 text-burgundy hover:underline">
                Clear search
              </button>
            )}
            {(category || filtered || ordering) && (
              <Link to="/products" className="eyebrow py-1 text-burgundy hover:underline">
                View all products
              </Link>
            )}
          </p>
        )}
      </header>

      {products.status === 'loading' && <ProductGridSkeleton />}

      {products.status === 'error' &&
        (isNotFound(products.error) ? (
          // DRF answers 404 for a page number past the last page.
          <StatusMessage
            title="This page does not exist"
            action={
              <Link to={pageLink(1)} className="btn-outline">
                Go to the first page
              </Link>
            }
          >
            There are fewer products than this page number suggests.
          </StatusMessage>
        ) : (
          <StatusMessage
            role="alert"
            title="We couldn't load the collection"
            action={
              <button type="button" className="btn-outline" onClick={products.retry}>
                Try again
              </button>
            }
          >
            Please check your connection and try again.
          </StatusMessage>
        ))}

      {products.status === 'success' &&
        (products.data.results.length > 0 ? (
          <>
            <ProductGrid products={products.data.results} />
            <Pagination page={page} totalPages={totalPages} pageLink={pageLink} />
          </>
        ) : filtered ? (
          <StatusMessage
            title="No products match your filters"
            action={
              <Link to={filterLink({ min_price: '', max_price: '', availability: '' })} className="btn-outline">
                Clear filters
              </Link>
            }
          >
            Try other filters to see more products.
          </StatusMessage>
        ) : search ? (
          <StatusMessage
            title="No products found"
            action={
              <button type="button" className="btn-outline" onClick={() => applySearch('')}>
                Clear search
              </button>
            }
          >
            Nothing matches “{search}”. Try another name, scent or collection.
          </StatusMessage>
        ) : (
          <StatusMessage
            title="No products here yet"
            action={
              <Link to="/products" className="btn-outline">
                View all products
              </Link>
            }
          >
            This selection is being prepared. Please come back soon.
          </StatusMessage>
        ))}
    </div>
  )
}
