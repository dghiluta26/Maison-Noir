import { useState } from 'react'
import { Link } from 'react-router'
import { AdminSearch } from '../../components/admin/AdminSearch'
import { AdminError, AdminLoading } from '../../components/admin/AdminStates'
import { Pagination } from '../../components/catalog/Pagination'
import { Stars } from '../../components/reviews/Stars'
import { SelectField } from '../../components/ui/SelectField'
import { StatusMessage } from '../../components/ui/StatusMessage'
import { useAsync } from '../../hooks/useAsync'
import { useListParams } from '../../hooks/useListParams'
import { ADMIN_REVIEWS_PAGE_SIZE, getAdminReviews, setReviewHidden } from '../../services/adminReviewService'
import { isNotFound, isUnauthorized } from '../../services/errors'
import type { AdminReview } from '../../types/admin'
import { formatDate } from '../../utils/orders'
import { formatReviewCount } from '../../utils/reviews'

const FILTERS = [
  { label: 'All', value: '' },
  { label: 'Shown', value: 'false' },
  { label: 'Hidden', value: 'true' },
]
const RATINGS = ['5', '4', '3', '2', '1']

/** A value from the URL, or "" when the server would refuse it. */
function allowed(value: string, values: string[]): string {
  return values.includes(value) ? value : ''
}

/** Reviews of all products, newest first. Filters, search and page are kept in the URL. */
export function AdminReviewsPage() {
  const list = useListParams()
  const { page } = list
  const search = list.get('search')
  const hidden = allowed(list.get('is_hidden'), ['true', 'false'])
  const rating = allowed(list.get('rating'), RATINGS)
  const reviews = useAsync(
    () => getAdminReviews({ search, is_hidden: hidden, rating, page }),
    [search, hidden, rating, page],
  )

  // 401: <RequireAuth> redirects to the sign-in page.
  if (reviews.status === 'error' && isUnauthorized(reviews.error)) return null

  return (
    <>
      <title>Reviews — MAISON NOIR administration</title>
      <p className="eyebrow">Administration</p>
      <div className="mt-2 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h1 className="text-4xl sm:text-5xl">Reviews</h1>
        {reviews.status === 'success' && (
          <p aria-live="polite" className="text-sm text-espresso-soft">
            {formatReviewCount(reviews.data.count)}
          </p>
        )}
      </div>
      <p className="mt-4 max-w-2xl text-sm leading-relaxed text-espresso-soft">
        Hidden reviews are not shown in the shop and do not count in the average rating.
      </p>

      <nav aria-label="Review visibility" className="mt-8">
        <ul className="flex gap-6 border-b border-line">
          {FILTERS.map((filter) => {
            const active = filter.value === hidden
            return (
              <li key={filter.label}>
                <Link
                  to={list.linkTo({ is_hidden: filter.value })}
                  aria-current={active ? 'page' : undefined}
                  className={`-mb-px inline-block border-b-2 pb-3 text-xs font-semibold tracking-[0.14em] uppercase ${
                    active ? 'border-burgundy text-espresso' : 'border-transparent text-espresso-soft hover:text-burgundy'
                  }`}
                >
                  {filter.label}
                </Link>
              </li>
            )
          })}
        </ul>
      </nav>

      <div className="my-6 flex flex-wrap items-end gap-x-8 gap-y-5">
        <AdminSearch
          label="Search reviews"
          placeholder="Product, customer or text"
          value={search}
          onSearch={(term) => list.update({ search: term })}
        />
        <SelectField
          label="Rating"
          name="rating"
          className="w-44"
          value={rating}
          onChange={(event) => list.update({ rating: event.target.value })}
        >
          <option value="">All ratings</option>
          {RATINGS.map((value) => (
            <option key={value} value={value}>
              {value === '1' ? '1 star' : `${value} stars`}
            </option>
          ))}
        </SelectField>
      </div>

      {reviews.status === 'loading' && <AdminLoading label="Loading reviews…" />}
      {reviews.status === 'error' &&
        (isNotFound(reviews.error) ? (
          <StatusMessage
            title="This page does not exist"
            action={
              <Link to={list.pageLink(1)} className="btn-outline">
                Go to the first page
              </Link>
            }
          />
        ) : (
          <AdminError title="We couldn't load the reviews" onRetry={reviews.retry} />
        ))}
      {reviews.status === 'success' &&
        (reviews.data.results.length === 0 ? (
          <StatusMessage title="No reviews found">No review matches this filter and search.</StatusMessage>
        ) : (
          <>
            <ul className="space-y-3">
              {reviews.data.results.map((review) => (
                <li key={review.id}>
                  <ReviewRow initial={review} />
                </li>
              ))}
            </ul>
            <Pagination
              page={page}
              totalPages={Math.ceil(reviews.data.count / ADMIN_REVIEWS_PAGE_SIZE)}
              pageLink={list.pageLink}
            />
          </>
        ))}
    </>
  )
}

/** A review stays in the list after it is hidden or shown, so the change can be undone. */
function ReviewRow({ initial }: { initial: AdminReview }) {
  const [review, setReview] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  const { product, customer } = review
  const author = `${customer.first_name} ${customer.last_name}`.trim()

  async function toggle() {
    if (busy) return
    setBusy(true)
    setFailed(false)
    try {
      setReview(await setReviewHidden(review.id, !review.is_hidden))
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <article className="grid gap-5 border border-line bg-ivory p-5 md:grid-cols-[minmax(0,1fr)_9rem] md:gap-8">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <Stars rating={review.rating} />
          <span role="status" className="text-xs font-semibold text-burgundy">
            {review.is_hidden && 'Hidden'}
          </span>
        </div>
        <h2 className="mt-2 text-xl break-words">
          <Link to={`/admin/products/${product.slug}`} className="hover:text-burgundy">
            {product.name}
          </Link>
        </h2>
        <p className="mt-2 max-w-prose text-sm leading-relaxed break-words whitespace-pre-line">
          {review.comment || <span className="text-espresso-soft">No text, only a rating.</span>}
        </p>
        <p className="mt-3 text-xs break-words text-espresso-soft">
          {author} · <span className="break-all">{customer.email}</span> · {formatDate(review.created_at)}
        </p>
      </div>
      <div className="md:text-right">
        <button
          type="button"
          aria-disabled={busy}
          aria-label={`${review.is_hidden ? 'Show' : 'Hide'} the review of ${product.name} by ${author}`}
          onClick={() => void toggle()}
          className="btn-outline w-full px-4"
        >
          {review.is_hidden ? 'Show' : 'Hide'}
        </button>
        <p role="alert" className="mt-2 text-xs text-burgundy">
          {failed && 'The change was not saved. Please try again.'}
        </p>
      </div>
    </article>
  )
}
