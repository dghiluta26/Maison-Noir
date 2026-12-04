/**
 * Product reviews service.
 *   GET /api/products/{slug}/reviews/ -> Paginated<Review>, newest first, ?page=
 */
import type { Paginated } from '../types/catalog'
import type { Review } from '../types/review'
import { apiGet } from './apiClient'

/** One page of visible reviews. */
export async function getReviews(slug: string, page = 1): Promise<Paginated<Review>> {
  return apiGet<Paginated<Review>>(`/products/${encodeURIComponent(slug)}/reviews/?page=${page}`)
}
