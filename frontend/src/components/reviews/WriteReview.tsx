import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router'
import { useAsync } from '../../hooks/useAsync'
import { useAuth } from '../../hooks/useAuth'
import { ApiError } from '../../services/errors'
import { createReview, getOwnReview } from '../../services/reviewService'
import type { OwnReview } from '../../types/review'
import { toFormFeedback, type FormErrors } from '../../utils/authForms'
import { TextAreaField } from '../ui/TextAreaField'
import { RatingInput } from './RatingInput'

/** Same limit as the server. */
const MAX_COMMENT_LENGTH = 2000
const noteClass = 'border-l-2 border-champagne bg-ivory px-4 py-3 text-sm'

interface WriteReviewProps {
  slug: string
  /** The reviews of the product may have changed. */
  onReviewed: () => void
}

/** Review form for customers who bought the product; the others see why they cannot write one. */
export function WriteReview(props: WriteReviewProps) {
  const { status, user } = useAuth()
  const location = useLocation()

  if (status === 'loading') return null
  if (!user) {
    return (
      <p className={noteClass}>
        Did you buy this product?{' '}
        <Link
          to="/login"
          state={{ from: `${location.pathname}${location.search}` }}
          className="font-semibold text-burgundy underline underline-offset-4"
        >
          Sign in
        </Link>{' '}
        to write a review.
      </p>
    )
  }
  return <CustomerReview key={user.id} {...props} />
}

function CustomerReview({ slug, onReviewed }: WriteReviewProps) {
  const own = useAsync(() => getOwnReview(slug), [slug])
  const [written, setWritten] = useState<OwnReview | null>(null)
  const thanksRef = useRef<HTMLParagraphElement>(null)

  // The form that had the focus is gone.
  useEffect(() => {
    if (written) thanksRef.current?.focus()
  }, [written])

  if (written) {
    return (
      <p ref={thanksRef} tabIndex={-1} className={noteClass}>
        Thank you for your review.
      </p>
    )
  }
  if (own.status === 'loading') return null
  if (own.status === 'error') {
    return (
      <div role="alert" className={noteClass}>
        We couldn't check whether you can write a review.{' '}
        <button type="button" onClick={own.retry} className="font-semibold text-burgundy underline underline-offset-4">
          Try again
        </button>
      </div>
    )
  }
  if (own.data.can_review) {
    return (
      <ReviewForm
        slug={slug}
        onRefused={() => {
          own.retry()
          onReviewed()
        }}
        onWritten={(review) => {
          setWritten(review)
          onReviewed()
        }}
      />
    )
  }
  return (
    <p role="status" className={noteClass}>
      {own.data.review?.is_hidden
        ? 'You have already reviewed this product. Your review is not shown in the shop.'
        : own.data.review
          ? 'You have already reviewed this product. Thank you.'
          : 'Reviews come from customers who bought the product. After your order is paid, you can write yours here.'}
    </p>
  )
}

interface ReviewFormProps {
  slug: string
  onWritten: (review: OwnReview) => void
  /** The customer can no longer review the product, e.g. it was reviewed in another tab. */
  onRefused: () => void
}

function ReviewForm({ slug, onWritten, onRefused }: ReviewFormProps) {
  const [rating, setRating] = useState(0)
  const [comment, setComment] = useState('')
  const [errors, setErrors] = useState<FormErrors<'rating' | 'comment'>>({})
  const [message, setMessage] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  function handleRating(value: number) {
    setRating(value)
    setErrors(({ comment: commentError }) => ({ comment: commentError }))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    setMessage(null)
    if (rating === 0) {
      setErrors({ rating: 'Please choose a rating.' })
      event.currentTarget.querySelector<HTMLInputElement>('input[name="rating"]')?.focus()
      return
    }
    setErrors({})
    setBusy(true)
    try {
      onWritten(await createReview(slug, { rating, comment: comment.trim() }))
    } catch (error) {
      if (error instanceof ApiError && [403, 409].includes(error.status)) {
        onRefused()
        return
      }
      const feedback = toFormFeedback<'rating' | 'comment'>(error)
      setErrors(feedback.fields)
      setMessage(feedback.message)
      setBusy(false)
    }
  }

  return (
    <form noValidate onSubmit={(event) => void handleSubmit(event)} className="border border-line bg-ivory p-5 sm:p-8">
      <h3 className="text-2xl">Write a review</h3>
      <p className="mt-2 text-sm text-espresso-soft">
        Your first name and the first letter of your last name are shown with it.
      </p>
      <div className="mt-6">
        <RatingInput value={rating} onChange={handleRating} error={errors.rating} />
      </div>
      <TextAreaField
        className="mt-5"
        label="Your review (optional)"
        name="comment"
        rows={5}
        maxLength={MAX_COMMENT_LENGTH}
        value={comment}
        error={errors.comment}
        onChange={(event) => setComment(event.target.value)}
      />
      {message && (
        <p role="alert" className="mt-4 text-sm text-burgundy">
          {message}
        </p>
      )}
      <button type="submit" disabled={busy} className="btn-primary mt-6">
        {busy ? 'Publishing…' : 'Publish review'}
      </button>
    </form>
  )
}
