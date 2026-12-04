/**
 * Admin review service: reviews can only be hidden or shown again.
 *
 *   GET   /api/admin/reviews/        ?search= &is_hidden= &rating= &page=
 *   PATCH /api/admin/reviews/{id}/   {"is_hidden": true | false}
 *
 * The server allows only administrators (403).
 */
import type { AdminReview, AdminReviewQuery } from '../types/admin'
import type { Paginated } from '../types/catalog'
import { authRequest } from './authService'

export const ADMIN_REVIEWS_PAGE_SIZE = 20

export function getAdminReviews(query: AdminReviewQuery): Promise<Paginated<AdminReview>> {
  const params = new URLSearchParams({ page_size: String(ADMIN_REVIEWS_PAGE_SIZE) })
  for (const [name, value] of Object.entries(query)) {
    if (value) params.set(name, String(value))
  }
  return authRequest(`/admin/reviews/?${params}`)
}

export function setReviewHidden(id: number, isHidden: boolean): Promise<AdminReview> {
  return authRequest(`/admin/reviews/${id}/`, { method: 'PATCH', body: { is_hidden: isHidden } })
}
