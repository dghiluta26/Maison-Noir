/**
 * Product reviews service.
 *   GET  /api/products/{slug}/reviews/      -> Paginated<Review>, newest first, ?page=
 *   POST /api/products/{slug}/reviews/      -> OwnReview (403 not a buyer, 409 already reviewed)
 *   GET  /api/products/{slug}/reviews/mine/ -> OwnReviewState
 */
import type { Paginated } from '../types/catalog'
import type { OwnReview, OwnReviewState, Review, ReviewPayload } from '../types/review'
import { apiGet } from './apiClient'
import { authRequest } from './authService'

/** One page of visible reviews. */
export async function getReviews(slug: string, page = 1): Promise<Paginated<Review>> {
  return apiGet<Paginated<Review>>(`/products/${encodeURIComponent(slug)}/reviews/?page=${page}`)
}

export function getOwnReview(slug: string): Promise<OwnReviewState> {
  return authRequest<OwnReviewState>(`/products/${encodeURIComponent(slug)}/reviews/mine/`)
}

export function createReview(slug: string, payload: ReviewPayload): Promise<OwnReview> {
  return authRequest<OwnReview>(`/products/${encodeURIComponent(slug)}/reviews/`, { method: 'POST', body: payload })
}
