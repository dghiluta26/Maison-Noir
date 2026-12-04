/** Public review (GET /api/products/{slug}/reviews/). */
export interface Review {
  id: number
  /** For example "Ana P.". */
  author: string
  /** 1 to 5. */
  rating: number
  /** "" when the customer left only a rating. */
  comment: string
  created_at: string
}

/** The customer's own review; a hidden one is not shown in the shop. */
export interface OwnReview extends Review {
  is_hidden: boolean
}

/** GET /api/products/{slug}/reviews/mine/ */
export interface OwnReviewState {
  review: OwnReview | null
  can_review: boolean
  reason: 'already_reviewed' | 'not_verified_buyer' | null
}

export interface ReviewPayload {
  rating: number
  comment: string
}
