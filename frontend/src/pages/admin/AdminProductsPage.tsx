import { Link, useLocation } from 'react-router'
import { AdminSearch } from '../../components/admin/AdminSearch'
import { AdminError, AdminLoading } from '../../components/admin/AdminStates'
import { Pagination } from '../../components/catalog/Pagination'
import { ProductImageFrame } from '../../components/catalog/ProductImageFrame'
import { StatusMessage } from '../../components/ui/StatusMessage'
import { useAsync } from '../../hooks/useAsync'
import { useListParams } from '../../hooks/useListParams'
import { ADMIN_PRODUCTS_PAGE_SIZE, getAdminProducts } from '../../services/adminCatalogService'
import { isNotFound, isUnauthorized } from '../../services/errors'
import type { AdminProduct } from '../../types/adminCatalog'
import { formatPrice } from '../../utils/format'

const FILTERS = [
  { label: 'All', value: '' },
  { label: 'Active', value: 'true' },
  { label: 'Inactive', value: 'false' },
]

/** All products, including inactive ones. Filter, search and page are kept in the URL. */
export function AdminProductsPage() {
  const list = useListParams()
  const { page } = list
  const search = list.get('search')
  const isActive = list.get('is_active')
  const products = useAsync(() => getAdminProducts({ search, is_active: isActive, page }), [search, isActive, page])
  const deleted = (useLocation().state as { deleted?: string } | null)?.deleted

  // 401: <RequireAuth> redirects to the sign-in page.
  if (products.status === 'error' && isUnauthorized(products.error)) return null

  return (
    <>
      <title>Products — MAISON NOIR administration</title>
      <p className="eyebrow">Administration</p>
      <div className="mt-2 flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <h1 className="text-4xl sm:text-5xl">Products</h1>
        <Link to="/admin/products/new" className="btn-primary w-full sm:w-auto">
          Add product
        </Link>
      </div>

      {deleted && (
        <p role="status" className="mt-6 border border-champagne bg-ivory px-4 py-3 text-sm break-words">
          {deleted} was deleted.
        </p>
      )}

      <nav aria-label="Product state" className="mt-8">
        <ul className="flex gap-6 border-b border-line">
          {FILTERS.map(({ label, value }) => (
            <li key={label}>
              <Link
                to={list.linkTo({ is_active: value })}
                aria-current={value === isActive ? 'page' : undefined}
                className={`-mb-px inline-block border-b-2 pb-3 text-xs font-semibold tracking-[0.14em] uppercase ${
                  value === isActive
                    ? 'border-burgundy text-espresso'
                    : 'border-transparent text-espresso-soft hover:text-burgundy'
                }`}
              >
                {label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>

      <div className="my-6 flex flex-wrap items-center justify-between gap-4">
        <AdminSearch
          label="Search products"
          placeholder="Name, code or collection"
          value={search}
          onSearch={(term) => list.update({ search: term })}
        />
        {products.status === 'success' && (
          <p aria-live="polite" className="text-sm text-espresso-soft">
            {products.data.count} {products.data.count === 1 ? 'product' : 'products'}
          </p>
        )}
      </div>

      {products.status === 'loading' && <AdminLoading label="Loading products…" />}
      {products.status === 'error' &&
        (isNotFound(products.error) ? (
          <StatusMessage
            title="This page does not exist"
            action={
              <Link to={list.pageLink(1)} className="btn-outline">
                Go to the first page
              </Link>
            }
          />
        ) : (
          <AdminError title="We couldn't load the products" onRetry={products.retry} />
        ))}
      {products.status === 'success' &&
        (products.data.results.length === 0 ? (
          <StatusMessage title="No products found">No product matches this filter and search.</StatusMessage>
        ) : (
          <>
            <ul className="space-y-3">
              {products.data.results.map((product) => (
                <li key={product.id}>
                  <ProductRow product={product} />
                </li>
              ))}
            </ul>
            <Pagination
              page={page}
              totalPages={Math.ceil(products.data.count / ADMIN_PRODUCTS_PAGE_SIZE)}
              pageLink={list.pageLink}
            />
          </>
        ))}
    </>
  )
}

function ProductRow({ product }: { product: AdminProduct }) {
  return (
    <Link
      to={`/admin/products/${product.slug}`}
      className="flex items-center gap-4 border border-line bg-ivory p-4 transition-colors hover:border-burgundy sm:gap-6"
    >
      <span className="block w-14 shrink-0">
        <ProductImageFrame image={product.primary_image} productName={product.name} />
      </span>
      <span className="grid min-w-0 flex-1 gap-2 md:grid-cols-[minmax(0,1fr)_7rem_7rem_5rem] md:items-center md:gap-6">
        <span className="min-w-0">
          <span className="block font-serif text-lg leading-snug break-words">{product.name}</span>
          <span className="block text-xs text-espresso-soft">
            {product.sku} · {product.category.name}
          </span>
        </span>
        <span className="text-sm font-semibold md:text-right">{formatPrice(product.price)}</span>
        <span className={`text-sm md:text-right ${product.in_stock ? 'text-espresso-soft' : 'text-burgundy'}`}>
          {product.in_stock ? `${product.stock_quantity} in stock` : 'Out of stock'}
        </span>
        <span className={`text-xs font-semibold ${product.is_active ? '' : 'text-burgundy'}`}>
          {product.is_active ? 'Active' : 'Inactive'}
        </span>
      </span>
    </Link>
  )
}
