import { Link, useLocation } from 'react-router'
import { AdminError, AdminLoading } from '../../components/admin/AdminStates'
import type { AdminGroup, GroupKind } from '../../components/admin/groupKinds'
import { StatusMessage } from '../../components/ui/StatusMessage'
import { useAsync } from '../../hooks/useAsync'
import { isUnauthorized } from '../../services/errors'

/** All categories or all collections, in store order. */
export function AdminGroupsPage({ kind }: { kind: GroupKind }) {
  const groups = useAsync(kind.list, [kind])
  const deleted = (useLocation().state as { deleted?: string } | null)?.deleted

  // 401: <RequireAuth> redirects to the sign-in page.
  if (groups.status === 'error' && isUnauthorized(groups.error)) return null

  return (
    <>
      <title>{`${kind.title} — MAISON NOIR administration`}</title>
      <p className="eyebrow">Administration</p>
      <div className="mt-2 flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <h1 className="text-4xl sm:text-5xl">{kind.title}</h1>
        <Link to={`${kind.path}/new`} className="btn-primary w-full sm:w-auto">
          Add {kind.singular}
        </Link>
      </div>

      {deleted && (
        <p role="status" className="mt-6 border border-champagne bg-ivory px-4 py-3 text-sm break-words">
          {deleted} was deleted.
        </p>
      )}

      <div className="mt-8">
        {groups.status === 'loading' && <AdminLoading label={`Loading the ${kind.title.toLowerCase()}…`} />}
        {groups.status === 'error' && (
          <AdminError title={`We couldn't load the ${kind.title.toLowerCase()}`} onRetry={groups.retry} />
        )}
        {groups.status === 'success' &&
          (groups.data.length === 0 ? (
            <StatusMessage title={`No ${kind.title.toLowerCase()} yet`}>Add the first one.</StatusMessage>
          ) : (
            <ul className="space-y-3">
              {groups.data.map((group) => (
                <li key={group.id}>
                  <GroupRow kind={kind} group={group} />
                </li>
              ))}
            </ul>
          ))}
      </div>
    </>
  )
}

function GroupRow({ kind, group }: { kind: GroupKind; group: AdminGroup }) {
  const about = 'tagline' in group ? group.tagline || group.description : group.description
  return (
    <Link
      to={`${kind.path}/${group.slug}`}
      className="grid gap-2 border border-line bg-ivory p-4 transition-colors hover:border-burgundy sm:grid-cols-[minmax(0,1fr)_7rem] sm:items-center sm:gap-6 sm:px-6"
    >
      <span className="min-w-0">
        <span className="block font-serif text-lg leading-snug break-words">{group.name}</span>
        {about && <span className="mt-1 line-clamp-2 text-xs text-espresso-soft">{about}</span>}
      </span>
      <span className="text-sm text-espresso-soft sm:text-right">
        {group.product_count} {group.product_count === 1 ? 'product' : 'products'}
      </span>
    </Link>
  )
}
