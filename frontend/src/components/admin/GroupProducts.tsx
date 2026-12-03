import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useAsync } from '../../hooks/useAsync'
import { deleteProduct, getAdminProduct, getAllAdminProducts, updateProduct } from '../../services/adminCatalogService'
import { isUnauthorized } from '../../services/errors'
import type { AdminProduct } from '../../types/adminCatalog'
import { formatPrice } from '../../utils/format'
import { formFeedback } from '../../utils/productForm'
import { FormAlert } from '../auth/AuthCard'
import { ProductImageFrame } from '../catalog/ProductImageFrame'
import { ConfirmDialog } from '../ui/ConfirmDialog'
import { SelectField } from '../ui/SelectField'
import { AdminError, AdminLoading } from './AdminStates'
import type { AdminGroup, GroupKind } from './groupKinds'

interface GroupProductsProps {
  kind: GroupKind
  group: AdminGroup
  /** Called when a product was added, moved or deleted. */
  onCountChange: (count: number) => void
}

/** Products of a category or collection: open, add, move to another one, or delete. */
export function GroupProducts(props: GroupProductsProps) {
  const { kind } = props
  const data = useAsync(async () => {
    const [products, groups] = await Promise.all([getAllAdminProducts(), kind.list()])
    return { products, groups }
  }, [kind])

  if (data.status === 'loading') return <AdminLoading label="Loading the products…" />
  if (data.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(data.error)) return null
    return <AdminError title="We couldn't load the products" onRetry={data.retry} />
  }
  return <ProductsEditor {...props} {...data.data} />
}

interface ProductsEditorProps extends GroupProductsProps {
  products: AdminProduct[]
  groups: AdminGroup[]
}

function ProductsEditor({ kind, group, onCountChange, products, groups }: ProductsEditorProps) {
  const field = kind.productField
  const [all, setAll] = useState(products)
  const [toAdd, setToAdd] = useState('')
  const [dialog, setDialog] = useState<{ action: 'move' | 'delete'; product: AdminProduct } | null>(null)
  const [target, setTarget] = useState('')
  const [targetError, setTargetError] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  const inGroup = (product: AdminProduct) => product[field]?.slug === group.slug
  const members = all.filter(inGroup)
  const others = all.filter((product) => !inGroup(product))
  const otherGroups = groups.filter(({ slug }) => slug !== group.slug)

  function show(changed: AdminProduct[]) {
    setAll(changed)
    onCountChange(changed.filter(inGroup).length)
  }

  function replace(saved: AdminProduct) {
    show(all.map((product) => (product.id === saved.id ? saved : product)))
  }

  async function run(change: () => Promise<string>) {
    setBusy(true)
    setNotice('')
    setError('')
    try {
      setNotice(await change())
    } catch (err) {
      if (!isUnauthorized(err)) setError(formFeedback(err).message ?? 'The change could not be saved.')
    } finally {
      setBusy(false)
      setDialog(null)
    }
  }

  function handleAdd(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!toAdd) {
      setNotice('')
      setError('Choose a product first.')
      return
    }
    void run(async () => {
      const saved = await updateProduct(toAdd, { [field]: group.slug })
      replace(saved)
      setToAdd('')
      return `${saved.name} was added.`
    })
  }

  function handleMove(product: AdminProduct) {
    if (!target) {
      setTargetError(`Choose a ${kind.singular}.`)
      return
    }
    void run(async () => {
      const saved = await updateProduct(product.slug, { [field]: target })
      replace(saved)
      return `${saved.name} was moved to ${saved[field]?.name}.`
    })
  }

  function handleDelete(product: AdminProduct) {
    void run(async () => {
      if (await deleteProduct(product.slug)) {
        show(all.filter(({ id }) => id !== product.id))
        return `${product.name} was deleted.`
      }
      replace(await getAdminProduct(product.slug))
      return `${product.name} appears in orders, so it was deactivated instead of deleted.`
    })
  }

  function openDialog(action: 'move' | 'delete', product: AdminProduct) {
    setTarget('')
    setTargetError('')
    setDialog({ action, product })
  }

  return (
    <div>
      <form noValidate onSubmit={handleAdd} className="grid items-end gap-4 md:grid-cols-[minmax(0,1fr)_auto_auto]">
        <SelectField
          label="Add an existing product"
          id="group-add"
          name="product"
          value={toAdd}
          onChange={(event) => setToAdd(event.target.value)}
        >
          <option value="">Choose a product</option>
          {others.map((product) => (
            <option key={product.id} value={product.slug}>
              {product.name} (now in {product[field]?.name})
            </option>
          ))}
        </SelectField>
        <button type="submit" className="btn-primary" disabled={busy}>
          Add
        </button>
        <Link to={`/admin/products/new?${field}=${encodeURIComponent(group.slug)}`} className="btn-outline">
          New product
        </Link>
      </form>
      <p className="mt-2 text-xs text-espresso-soft">
        Each product has exactly one {kind.singular}: adding it here moves it from the one it is in now.
      </p>

      <div className="mt-6 empty:hidden">
        {notice && (
          <p role="status" className="border border-champagne px-4 py-3 text-sm break-words">
            {notice}
          </p>
        )}
        {error && <FormAlert>{error}</FormAlert>}
      </div>

      {members.length === 0 ? (
        <p className="mt-6 text-sm text-espresso-soft">This {kind.singular} has no products.</p>
      ) : (
        <ul className="mt-6 divide-y divide-line border-y border-line">
          {members.map((product) => (
            <li key={product.id} className="flex flex-wrap items-center gap-x-6 gap-y-3 py-4">
              <Link
                to={`/admin/products/${product.slug}`}
                className="flex min-w-0 flex-1 basis-60 items-center gap-4 hover:text-burgundy"
              >
                <span className="block w-12 shrink-0">
                  <ProductImageFrame image={product.primary_image} productName={product.name} />
                </span>
                <span className="min-w-0">
                  <span className="block font-serif text-lg leading-snug break-words">{product.name}</span>
                  <span className="block text-xs text-espresso-soft">
                    {product.sku} · {formatPrice(product.price)} · {product.stock_quantity} in stock
                    {!product.is_active && <span className="font-semibold text-burgundy"> · Inactive</span>}
                  </span>
                </span>
              </Link>
              <span className="flex gap-6 text-xs">
                <button
                  type="button"
                  aria-label={`Move ${product.name} to another ${kind.singular}`}
                  disabled={busy}
                  onClick={() => openDialog('move', product)}
                  className="cursor-pointer py-1 hover:text-burgundy hover:underline"
                >
                  Move
                </button>
                <button
                  type="button"
                  aria-label={`Delete ${product.name}`}
                  disabled={busy}
                  onClick={() => openDialog('delete', product)}
                  className="cursor-pointer py-1 text-burgundy hover:underline"
                >
                  Delete
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}

      {dialog?.action === 'move' && (
        <ConfirmDialog
          title={`Move ${dialog.product.name}?`}
          confirmLabel="Move product"
          busy={busy}
          onConfirm={() => handleMove(dialog.product)}
          onClose={() => setDialog(null)}
        >
          <p>It leaves this {kind.singular} and stays in Products.</p>
          <SelectField
            label={`New ${kind.singular}`}
            id="group-target"
            name="target"
            className="mt-4"
            value={target}
            error={targetError}
            onChange={(event) => {
              setTarget(event.target.value)
              setTargetError('')
            }}
          >
            <option value="">Choose a {kind.singular}</option>
            {otherGroups.map(({ slug, name }) => (
              <option key={slug} value={slug}>
                {name}
              </option>
            ))}
          </SelectField>
        </ConfirmDialog>
      )}
      {dialog?.action === 'delete' && (
        <ConfirmDialog
          title={`Delete ${dialog.product.name}?`}
          confirmLabel="Delete product"
          busy={busy}
          onConfirm={() => handleDelete(dialog.product)}
          onClose={() => setDialog(null)}
        >
          The product and its images are removed everywhere, or only deactivated if it appears in orders.
        </ConfirmDialog>
      )}
    </div>
  )
}
