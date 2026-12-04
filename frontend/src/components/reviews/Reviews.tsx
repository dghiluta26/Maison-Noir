import { useState } from 'react'
import { useAsync } from '../../hooks/useAsync'
import { getReviews } from '../../services/reviewService'
import type { Paginated, ProductDetail, ProductRating } from '../../types/catalog'
import type { Review } from '../../types/review'
import { formatDate } from '../../utils/orders'
import { formatReviewCount } from '../../utils/reviews'
import { Stars } from './Stars'
import { WriteReview } from './WriteReview'

interface ReviewsProps {
  product: ProductDetail
  /** Current rating: it changes when the customer adds a review. */
  rating: ProductRating
  onReviewed: () => void
}

/** "Reviews" section of the product page. */
export function Reviews({ product, rating, onReviewed }: ReviewsProps) {
  const reviews = useAsync(() => getReviews(product.slug), [product.slug])

  function handleReviewed() {
    reviews.retry()
    onReviewed()
  }

  return (
    <section
      id="reviews"
      aria-labelledby="reviews-title"
      className="mt-16 scroll-mt-24 border-t border-line pt-12 sm:mt-24 sm:pt-16"
    >
      <div className="grid gap-8 md:grid-cols-[14rem_minmax(0,1fr)] lg:grid-cols-[20rem_minmax(0,1fr)]">
        <div>
          <h2 id="reviews-title" tabIndex={-1} className="outline-none text-3xl sm:text-4xl">
            Reviews
          </h2>
          {rating.rating_average !== null && (
            <>
              <p className="mt-4 font-serif text-5xl">{rating.rating_average.toFixed(1)}</p>
              <Stars rating={rating.rating_average} className="mt-2 h-5" />
              <p className="mt-2 text-sm text-espresso-soft">{formatReviewCount(rating.review_count)}</p>
            </>
          )}
        </div>

        <div className="min-w-0 space-y-8">
          <WriteReview slug={product.slug} onReviewed={handleReviewed} />
          {reviews.status === 'loading' && (
            <p role="status" className="text-sm text-espresso-soft">
              Loading reviews…
            </p>
          )}
          {reviews.status === 'error' && (
            <div role="alert" className="text-sm">
              <p>We couldn't load the reviews.</p>
              <button type="button" className="btn-outline mt-4" onClick={reviews.retry}>
                Try again
              </button>
            </div>
          )}
          {reviews.status === 'success' && (
            <div>
              <ReviewList slug={product.slug} first={reviews.data} />
            </div>
          )}
        </div>
      </div>
    </section>
  )
}

/** The first page of reviews, and the next ones on request. */
function ReviewList({ slug, first }: { slug: string; first: Paginated<Review> }) {
  const [reviews, setReviews] = useState(first.results)
  const [page, setPage] = useState(1)
  const [hasMore, setHasMore] = useState(first.next !== null)
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)

  async function showMore() {
    setBusy(true)
    setFailed(false)
    try {
      const next = await getReviews(slug, page + 1)
      // A review written meanwhile moves the others, so one may come again.
      setReviews((shown) => [...shown, ...next.results.filter(({ id }) => !shown.some((review) => review.id === id))])
      setPage(page + 1)
      setHasMore(next.next !== null)
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }

  if (reviews.length === 0) {
    return <p className="text-sm text-espresso-soft">This product has no reviews yet.</p>
  }

  return (
    <>
      <ul className="divide-y divide-line border-y border-line">
        {reviews.map((review) => (
          <li key={review.id} className="py-6">
            <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
              <Stars rating={review.rating} />
              <time dateTime={review.created_at} className="text-xs text-espresso-soft">
                {formatDate(review.created_at)}
              </time>
            </div>
            {review.comment && (
              <p className="mt-3 max-w-prose leading-relaxed break-words whitespace-pre-line">{review.comment}</p>
            )}
            <p className="mt-3 text-sm font-semibold">{review.author}</p>
          </li>
        ))}
      </ul>
      {failed && (
        <p role="alert" className="mt-4 text-sm text-burgundy">
          We couldn't load more reviews. Please try again.
        </p>
      )}
      {hasMore && (
        <button type="button" disabled={busy} onClick={() => void showMore()} className="btn-outline mt-8">
          {busy ? 'Loading…' : 'Show more reviews'}
        </button>
      )}
    </>
  )
}
