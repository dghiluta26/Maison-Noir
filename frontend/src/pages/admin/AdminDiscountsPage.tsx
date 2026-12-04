import { Link, useLocation } from 'react-router'
import { AdminSearch } from '../../components/admin/AdminSearch'
import { AdminError, AdminLoading } from '../../components/admin/AdminStates'
import { Pagination } from '../../components/catalog/Pagination'
import { StatusMessage } from '../../components/ui/StatusMessage'
import { useAsync } from '../../hooks/useAsync'
import { useListParams } from '../../hooks/useListParams'
import { ADMIN_DISCOUNTS_PAGE_SIZE, getAdminDiscounts } from '../../services/adminDiscountService'
import { isNotFound, isUnauthorized } from '../../services/errors'
import type { AdminDiscount } from '../../types/adminDiscounts'
import { DISCOUNT_STATE_LABEL, formatDiscount, formatExpiry } from '../../utils/discountForm'

const FILTERS = [
  { label: 'All', value: '' },
  { label: 'Activated', value: 'true' },
  { label: 'Deactivated', value: 'false' },
]

/** Discount codes, newest first. Filter, search and page are kept in the URL. */
export function AdminDiscountsPage() {
  const list = useListParams()
  const { page } = list
  const search = list.get('search')
  const requested = list.get('is_active')
  const active = FILTERS.some((filter) => filter.value === requested) ? requested : ''
  const discounts = useAsync(() => getAdminDiscounts({ search, is_active: active, page }), [search, active, page])
  const deleted = (useLocation().state as { deleted?: string } | null)?.deleted

  // 401: <RequireAuth> redirects to the sign-in page.
  if (discounts.status === 'error' && isUnauthorized(discounts.error)) return null

  return (
    <>
      <title>Discount codes — MAISON NOIR administration</title>
      <p className="eyebrow">Administration</p>
      <div className="mt-2 flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <h1 className="text-4xl sm:text-5xl">Discount codes</h1>
        <Link to="/admin/discounts/new" className="btn-primary w-full sm:w-auto">
          Add discount code
        </Link>
      </div>

      {deleted && (
        <p role="status" className="mt-6 border border-champagne bg-ivory px-4 py-3 text-sm break-words">
          {deleted} was deleted.
        </p>
      )}

      <nav aria-label="Discount codes by status" className="mt-8">
        <ul className="flex flex-wrap gap-x-6 border-b border-line">
          {FILTERS.map((filter) => (
            <li key={filter.label}>
              <Link
                to={list.linkTo({ is_active: filter.value })}
                aria-current={filter.value === active ? 'page' : undefined}
                className={`-mb-px inline-block border-b-2 pb-3 text-xs font-semibold tracking-[0.14em] uppercase ${
                  filter.value === active
                    ? 'border-burgundy text-espresso'
                    : 'border-transparent text-espresso-soft hover:text-burgundy'
                }`}
              >
                {filter.label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>

      <div className="my-6">
        <AdminSearch
          label="Search discount codes"
          placeholder="Code"
          value={search}
          onSearch={(term) => list.update({ search: term })}
        />
      </div>

      {discounts.status === 'loading' && <AdminLoading label="Loading discount codes…" />}
      {discounts.status === 'error' &&
        (isNotFound(discounts.error) ? (
          <StatusMessage
            title="This page does not exist"
            action={
              <Link to={list.pageLink(1)} className="btn-outline">
                Go to the first page
              </Link>
            }
          />
        ) : (
          <AdminError title="We couldn't load the discount codes" onRetry={discounts.retry} />
        ))}
      {discounts.status === 'success' &&
        (discounts.data.results.length === 0 ? (
          <StatusMessage title="No discount codes found">
            {search || active ? 'No code matches this filter and search.' : 'Add the first one.'}
          </StatusMessage>
        ) : (
          <>
            <ul className="space-y-3">
              {discounts.data.results.map((discount) => (
                <li key={discount.id}>
                  <DiscountRow discount={discount} />
                </li>
              ))}
            </ul>
            <Pagination
              page={page}
              totalPages={Math.ceil(discounts.data.count / ADMIN_DISCOUNTS_PAGE_SIZE)}
              pageLink={list.pageLink}
            />
          </>
        ))}
    </>
  )
}

function DiscountRow({ discount }: { discount: AdminDiscount }) {
  return (
    <Link
      to={`/admin/discounts/${discount.id}`}
      className="grid gap-2 border border-line bg-ivory p-5 transition-colors hover:border-burgundy md:grid-cols-[minmax(0,1.4fr)_6rem_minmax(0,1.2fr)_minmax(0,1fr)_6rem] md:items-center md:gap-6"
    >
      <span className="font-serif text-xl break-all lining-nums">{discount.code}</span>
      <span className="text-sm font-semibold">{formatDiscount(discount)}</span>
      <span className="text-xs text-espresso-soft">Until {formatExpiry(discount.expires_at)}</span>
      <span className="text-sm">
        {discount.used_count} of {discount.max_uses} used
        {discount.held_count > 0 && (
          <span className="block text-xs text-espresso-soft">{discount.held_count} held by unpaid orders</span>
        )}
      </span>
      <span className={`text-xs font-semibold md:text-right ${discount.state === 'active' ? '' : 'text-burgundy'}`}>
        {DISCOUNT_STATE_LABEL[discount.state]}
      </span>
    </Link>
  )
}
