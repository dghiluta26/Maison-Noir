import type { FormEvent } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router'
import { CategoryNav } from '../components/catalog/CategoryNav'
import { FilterPanel } from '../components/catalog/FilterPanel'
import { Pagination } from '../components/catalog/Pagination'
import { ProductGrid, ProductGridSkeleton } from '../components/catalog/ProductGrid'
import { StatusMessage } from '../components/ui/StatusMessage'
import { useAsync } from '../hooks/useAsync'
import { CATALOGUE_PAGE_SIZE, getCategories, getProducts } from '../services/catalogService'
import { isNotFound } from '../services/errors'
import { changeFilters, readFilters } from '../utils/catalogueFilters'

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
  const filtered = min_price !== undefined || max_price !== undefined || availability !== undefined
  const activeCount = [min_price ?? max_price, availability, ordering].filter((value) => value !== undefined).length

  const products = useAsync(
    () => getProducts(filters),
    [search, category, min_price, max_price, availability, ordering, page],
  )
  // Without them, the page still works: no category links and the title "All products".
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

  function applyFilters(changes: Record<string, string>) {
    const movesPriceAgain = 'min_price' in changes && (min_price !== undefined || max_price !== undefined)
    setSearchParams(
      changeFilters(searchParams, changes),
      // Moving the price points again does not fill the history with every price.
      { preventScrollReset: true, replace: movesPriceAgain },
    )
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

        {categories.length > 0 && (
          <CategoryNav
            categories={categories}
            current={category}
            categoryLink={(slug) => filterLink({ category: slug })}
          />
        )}

        <form role="search" onSubmit={handleSearch} className="mt-8 flex w-full max-w-md">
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

        <FilterPanel filters={filters} activeCount={activeCount} onChange={applyFilters} />

        <div className="mt-4 flex min-h-7 items-center justify-between gap-4">
          <p className="text-sm text-espresso-soft" aria-live="polite">
            {products.status === 'success' && (
              <>
                {products.data.count} {products.data.count === 1 ? 'product' : 'products'}
                {totalPages > 1 && ` · Page ${page} of ${totalPages}`}
              </>
            )}
          </p>
          {(search || category || activeCount > 0) && (
            <Link to="/products" preventScrollReset className="eyebrow py-1 text-burgundy hover:underline">
              Clear all
            </Link>
          )}
        </div>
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
