import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { AdminError, AdminLoading } from '../../components/admin/AdminStates'
import { ProductForm } from '../../components/admin/ProductForm'
import { ProductImages } from '../../components/admin/ProductImages'
import { FormAlert } from '../../components/auth/AuthCard'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { Panel } from '../../components/ui/Panel'
import { StatusMessage } from '../../components/ui/StatusMessage'
import { useAsync } from '../../hooks/useAsync'
import {
  createProduct,
  deleteProduct,
  getAdminCategories,
  getAdminCollections,
  getAdminProduct,
  updateProduct,
} from '../../services/adminCatalogService'
import { isNotFound, isUnauthorized } from '../../services/errors'
import type { AdminCategory, AdminCollection, AdminProduct } from '../../types/adminCatalog'
import { formFeedback } from '../../utils/productForm'

interface Choices {
  categories: AdminCategory[]
  collections: AdminCollection[]
}

async function loadChoices(): Promise<Choices> {
  const [categories, collections] = await Promise.all([getAdminCategories(), getAdminCollections()])
  return { categories, collections }
}

/** Form for a new product; its images are added on the next page. */
export function AdminNewProductPage() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const choices = useAsync(loadChoices, [])

  if (choices.status === 'loading') return <AdminLoading label="Loading the form…" />
  if (choices.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(choices.error)) return null
    return <AdminError title="We couldn't load the form" onRetry={choices.retry} />
  }

  return (
    <>
      <title>New product — MAISON NOIR administration</title>
      <ProductsLink />
      <h1 className="mt-2 text-4xl sm:text-5xl">New product</h1>
      <div className="mt-8 max-w-4xl">
        <Panel title="Details">
          <ProductForm
            {...choices.data}
            preset={{ category: params.get('category') ?? '', collection: params.get('collection') ?? '' }}
            onSubmit={async (payload) => {
              const product = await createProduct(payload)
              navigate(`/admin/products/${product.slug}`, { replace: true, state: { created: true } })
              return product
            }}
          />
        </Panel>
      </div>
    </>
  )
}

/** One product: details, images and deletion. */
export function AdminProductPage() {
  const { slug = '' } = useParams()
  const data = useAsync(async () => {
    const [product, choices] = await Promise.all([getAdminProduct(slug), loadChoices()])
    return { product, choices }
  }, [slug])

  if (data.status === 'loading') return <AdminLoading label="Loading the product…" />
  if (data.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(data.error)) return null
    if (!isNotFound(data.error)) return <AdminError title="We couldn't load the product" onRetry={data.retry} />
    return (
      <StatusMessage
        title="Product not found"
        action={
          <Link to="/admin/products" className="btn-primary">
            All products
          </Link>
        }
      >
        This product does not exist or was deleted.
      </StatusMessage>
    )
  }
  return <ProductEditor key={data.data.product.id} loaded={data.data.product} choices={data.data.choices} />
}

function ProductEditor({ loaded, choices }: { loaded: AdminProduct; choices: Choices }) {
  const navigate = useNavigate()
  const created = (useLocation().state as { created?: boolean } | null)?.created
  const [product, setProduct] = useState(loaded)
  // Increased to show the saved values in the form again.
  const [formVersion, setFormVersion] = useState(0)
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState(created ? 'The product was added. You can upload its images now.' : '')
  const [error, setError] = useState('')

  async function handleDelete() {
    setBusy(true)
    setNotice('')
    setError('')
    try {
      if (await deleteProduct(product.slug)) {
        navigate('/admin/products', { replace: true, state: { deleted: product.name } })
        return
      }
      setProduct(await getAdminProduct(product.slug))
      setFormVersion((version) => version + 1)
      setNotice('This product appears in orders, so it was deactivated instead of deleted.')
    } catch (err) {
      if (!isUnauthorized(err)) setError(formFeedback(err).message ?? 'The product could not be deleted.')
    } finally {
      setBusy(false)
      setConfirming(false)
    }
  }

  return (
    <>
      <title>{`${product.name} — MAISON NOIR administration`}</title>
      <ProductsLink />
      <h1 className="mt-2 text-3xl break-words sm:text-5xl">{product.name}</h1>
      <p className="mt-3 flex flex-wrap gap-x-6 gap-y-2 text-sm text-espresso-soft">
        <span>{product.sku}</span>
        {product.is_active ? (
          <Link to={`/products/${product.slug}`} className="text-burgundy hover:underline">
            View in the store
          </Link>
        ) : (
          <span className="text-burgundy">Inactive: hidden from the store</span>
        )}
      </p>

      <div className="mt-6 empty:hidden">
        {notice && (
          <p role="status" className="border border-champagne bg-ivory px-4 py-3 text-sm">
            {notice}
          </p>
        )}
        {error && <FormAlert>{error}</FormAlert>}
      </div>

      <div className="mt-8 grid items-start gap-8 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Panel title="Details">
          <ProductForm
            key={formVersion}
            product={product}
            {...choices}
            onSubmit={async (_, changes) => {
              const saved = await updateProduct(product.slug, changes)
              setProduct(saved)
              setNotice('')
              return saved
            }}
          />
        </Panel>

        <div className="space-y-8">
          <Panel title="Images">
            {/* Only the images change: the form keeps what is being edited. */}
            <ProductImages product={product} onChange={(images) => setProduct((current) => ({ ...current, images }))} />
          </Panel>
          <Panel title="Delete product">
            <p className="text-sm leading-relaxed text-espresso-soft">
              A product that appears in orders is deactivated instead, so the order history stays complete.
            </p>
            <button type="button" className="btn-outline mt-5 w-full" onClick={() => setConfirming(true)}>
              Delete product
            </button>
          </Panel>
        </div>
      </div>

      {confirming && (
        <ConfirmDialog
          title={`Delete ${product.name}?`}
          confirmLabel="Delete product"
          busy={busy}
          onConfirm={() => void handleDelete()}
          onClose={() => setConfirming(false)}
        >
          The product and its images are removed, or only deactivated if it appears in orders.
        </ConfirmDialog>
      )}
    </>
  )
}

function ProductsLink() {
  return (
    <p className="eyebrow">
      <Link to="/admin/products" className="hover:text-burgundy">
        Products
      </Link>
    </p>
  )
}
