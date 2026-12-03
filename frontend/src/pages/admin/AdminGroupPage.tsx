import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { AdminError, AdminLoading } from '../../components/admin/AdminStates'
import { CollectionImage } from '../../components/admin/CollectionImage'
import { GroupForm } from '../../components/admin/GroupForm'
import { GroupProducts } from '../../components/admin/GroupProducts'
import type { AdminGroup, GroupKind } from '../../components/admin/groupKinds'
import { FormAlert } from '../../components/auth/AuthCard'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { Panel } from '../../components/ui/Panel'
import { StatusMessage } from '../../components/ui/StatusMessage'
import { useAsync } from '../../hooks/useAsync'
import { isNotFound, isUnauthorized } from '../../services/errors'
import { formFeedback } from '../../utils/productForm'

/** Form for a new category or collection. */
export function AdminNewGroupPage({ kind }: { kind: GroupKind }) {
  const navigate = useNavigate()
  return (
    <>
      <title>{`New ${kind.singular} — MAISON NOIR administration`}</title>
      <ListLink kind={kind} />
      <h1 className="mt-2 text-4xl sm:text-5xl">New {kind.singular}</h1>
      <div className="mt-8 max-w-4xl">
        <Panel title="Details">
          <GroupForm
            kind={kind}
            onSubmit={async (payload) => {
              const group = await kind.create(payload)
              navigate(`${kind.path}/${group.slug}`, { replace: true, state: { created: true } })
              return group
            }}
          />
        </Panel>
      </div>
    </>
  )
}

/** One category or collection: details, the collection's image, and deletion. */
export function AdminGroupPage({ kind }: { kind: GroupKind }) {
  const { slug = '' } = useParams()
  const group = useAsync(() => kind.get(slug), [kind, slug])

  if (group.status === 'loading') return <AdminLoading label={`Loading the ${kind.singular}…`} />
  if (group.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(group.error)) return null
    if (!isNotFound(group.error))
      return <AdminError title={`We couldn't load the ${kind.singular}`} onRetry={group.retry} />
    return (
      <StatusMessage
        title={`This ${kind.singular} was not found`}
        action={
          <Link to={kind.path} className="btn-primary">
            All {kind.title.toLowerCase()}
          </Link>
        }
      >
        It does not exist or was deleted.
      </StatusMessage>
    )
  }
  return <GroupEditor key={group.data.id} kind={kind} loaded={group.data} />
}

function GroupEditor({ kind, loaded }: { kind: GroupKind; loaded: AdminGroup }) {
  const navigate = useNavigate()
  const created = (useLocation().state as { created?: boolean } | null)?.created
  const [group, setGroup] = useState(loaded)
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState(created ? `The ${kind.singular} was added.` : '')
  const [error, setError] = useState('')
  const inUse = group.product_count > 0

  async function handleDelete() {
    setBusy(true)
    setNotice('')
    setError('')
    try {
      await kind.remove(group.slug)
      navigate(kind.path, { replace: true, state: { deleted: group.name } })
    } catch (err) {
      if (!isUnauthorized(err)) setError(formFeedback(err).message ?? `The ${kind.singular} could not be deleted.`)
      setConfirming(false)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <title>{`${group.name} — MAISON NOIR administration`}</title>
      <ListLink kind={kind} />
      <h1 className="mt-2 text-3xl break-words sm:text-5xl">{group.name}</h1>
      <p className="mt-3 text-sm text-espresso-soft">
        {group.product_count} {group.product_count === 1 ? 'product' : 'products'}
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
          <GroupForm
            kind={kind}
            group={group}
            onSubmit={async (_, changes) => {
              const saved = await kind.update(group.slug, changes)
              setGroup(saved)
              setNotice('')
              return saved
            }}
          />
        </Panel>

        <div className="space-y-8">
          {'image' in group && (
            <Panel title="Image">
              {/* Only the image changes: the form keeps what is being edited. */}
              <CollectionImage
                collection={group}
                onChange={(image) => setGroup((current) => ({ ...current, image }))}
              />
            </Panel>
          )}
          <Panel title={`Delete ${kind.singular}`}>
            <p className="text-sm leading-relaxed text-espresso-soft">
              {inUse
                ? `It still has products. Move or delete them first.`
                : `This ${kind.singular} has no products, so it can be deleted.`}
            </p>
            <button
              type="button"
              className="btn-outline mt-5 w-full"
              disabled={inUse}
              onClick={() => setConfirming(true)}
            >
              Delete {kind.singular}
            </button>
          </Panel>
        </div>
      </div>

      <div className="mt-8">
        <Panel title="Products">
          <GroupProducts
            kind={kind}
            group={group}
            onCountChange={(count) => setGroup((current) => ({ ...current, product_count: count }))}
          />
        </Panel>
      </div>

      {confirming && (
        <ConfirmDialog
          title={`Delete ${group.name}?`}
          confirmLabel={`Delete ${kind.singular}`}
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

function ListLink({ kind }: { kind: GroupKind }) {
  return (
    <p className="eyebrow">
      <Link to={kind.path} className="hover:text-burgundy">
        {kind.title}
      </Link>
    </p>
  )
}
