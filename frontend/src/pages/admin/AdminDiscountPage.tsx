import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { AdminError, AdminLoading } from '../../components/admin/AdminStates'
import { DiscountForm } from '../../components/admin/DiscountForm'
import { FormAlert } from '../../components/auth/AuthCard'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { Panel } from '../../components/ui/Panel'
import { StatusMessage } from '../../components/ui/StatusMessage'
import { useAsync } from '../../hooks/useAsync'
import { createDiscount, deleteDiscount, getAdminDiscount, updateDiscount } from '../../services/adminDiscountService'
import { isNotFound, isUnauthorized } from '../../services/errors'
import type { AdminDiscount } from '../../types/adminDiscounts'
import { DISCOUNT_STATE_LABEL, formatDiscount } from '../../utils/discountForm'
import { formFeedback } from '../../utils/productForm'

export function AdminNewDiscountPage() {
  const navigate = useNavigate()
  return (
    <>
      <title>New discount code — MAISON NOIR administration</title>
      <ListLink />
      <h1 className="mt-2 text-4xl sm:text-5xl">New discount code</h1>
      <div className="mt-8 max-w-4xl">
        <Panel title="Details">
          <DiscountForm
            onSubmit={async (payload) => {
              const discount = await createDiscount(payload)
              navigate(`/admin/discounts/${discount.id}`, { replace: true, state: { created: true } })
              return discount
            }}
          />
        </Panel>
      </div>
    </>
  )
}

/** One discount code: details, uses and deletion. */
export function AdminDiscountPage() {
  const { id = '' } = useParams()
  const discount = useAsync(() => getAdminDiscount(id), [id])

  if (discount.status === 'loading') return <AdminLoading label="Loading the discount code…" />
  if (discount.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(discount.error)) return null
    if (!isNotFound(discount.error))
      return <AdminError title="We couldn't load the discount code" onRetry={discount.retry} />
    return (
      <StatusMessage
        title="This discount code was not found"
        action={
          <Link to="/admin/discounts" className="btn-primary">
            All discount codes
          </Link>
        }
      >
        It does not exist or was deleted.
      </StatusMessage>
    )
  }
  return <DiscountEditor key={discount.data.id} loaded={discount.data} />
}

function DiscountEditor({ loaded }: { loaded: AdminDiscount }) {
  const navigate = useNavigate()
  const created = (useLocation().state as { created?: boolean } | null)?.created
  const [discount, setDiscount] = useState(loaded)
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState(created ? 'The discount code was added.' : '')
  const [error, setError] = useState('')

  async function handleDelete() {
    setBusy(true)
    setNotice('')
    setError('')
    try {
      await deleteDiscount(discount.id)
      navigate('/admin/discounts', { replace: true, state: { deleted: discount.code } })
    } catch (err) {
      if (!isUnauthorized(err)) setError(formFeedback(err).message ?? 'The discount code could not be deleted.')
      setConfirming(false)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <title>{`${discount.code} — MAISON NOIR administration`}</title>
      <ListLink />
      <h1 className="mt-2 text-3xl break-words lining-nums sm:text-5xl">{discount.code}</h1>
      <p className="mt-3 text-sm text-espresso-soft">
        {formatDiscount(discount)} · {DISCOUNT_STATE_LABEL[discount.state]}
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
          <DiscountForm
            discount={discount}
            onSubmit={async (_, changes) => {
              const saved = await updateDiscount(discount.id, changes)
              setDiscount(saved)
              setNotice('')
              return saved
            }}
          />
        </Panel>

        <div className="space-y-8">
          <Panel title="Uses">
            <dl className="space-y-3 text-sm">
              <UseRow label="Paid orders" value={discount.used_count} />
              <UseRow label="Held by unpaid orders" value={discount.held_count} />
              <UseRow label="Still available" value={discount.remaining_uses} />
            </dl>
          </Panel>
          <Panel title="Delete discount code">
            <p className="text-sm leading-relaxed text-espresso-soft">
              Only a code that no order ever had can be deleted. Deactivate the others.
            </p>
            <button
              type="button"
              className="btn-outline mt-5 w-full"
              disabled={discount.used_count + discount.held_count > 0}
              onClick={() => setConfirming(true)}
            >
              Delete discount code
            </button>
          </Panel>
        </div>
      </div>

      {confirming && (
        <ConfirmDialog
          title={`Delete ${discount.code}?`}
          confirmLabel="Delete discount code"
          busy={busy}
          onConfirm={() => void handleDelete()}
          onClose={() => setConfirming(false)}
        >
          This cannot be undone.
        </ConfirmDialog>
      )}
    </>
  )
}

function UseRow({ label, value }: { label: string; value: number }) {
  return (
    <div className="flex justify-between gap-4">
      <dt className="text-espresso-soft">{label}</dt>
      <dd className="font-semibold">{value}</dd>
    </div>
  )
}

function ListLink() {
  return (
    <p className="eyebrow">
      <Link to="/admin/discounts" className="hover:text-burgundy">
        Discount codes
      </Link>
    </p>
  )
}
