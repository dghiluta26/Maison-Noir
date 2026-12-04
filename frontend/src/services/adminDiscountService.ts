/**
 * Admin discount code service.
 *
 *   GET/POST           /api/admin/discount-codes/        ?search= &is_active= &page=
 *   GET/PATCH/DELETE   /api/admin/discount-codes/{id}/   the code itself cannot be changed
 *
 * The server allows only administrators (403). DELETE answers 409 for a code used by an order.
 */
import type { AdminDiscount, AdminDiscountQuery, DiscountPayload } from '../types/adminDiscounts'
import type { Paginated } from '../types/catalog'
import { authRequest } from './authService'

export const ADMIN_DISCOUNTS_PAGE_SIZE = 20

function discountPath(id: string | number): string {
  return `/admin/discount-codes/${encodeURIComponent(id)}/`
}

export function getAdminDiscounts(query: AdminDiscountQuery): Promise<Paginated<AdminDiscount>> {
  const params = new URLSearchParams({ page_size: String(ADMIN_DISCOUNTS_PAGE_SIZE) })
  for (const [name, value] of Object.entries(query)) {
    if (value) params.set(name, String(value))
  }
  return authRequest(`/admin/discount-codes/?${params}`)
}

export function getAdminDiscount(id: string): Promise<AdminDiscount> {
  return authRequest(discountPath(id))
}

export function createDiscount(payload: DiscountPayload): Promise<AdminDiscount> {
  return authRequest('/admin/discount-codes/', { method: 'POST', body: payload })
}

/** Changes only the given fields. */
export function updateDiscount(id: number, changes: Partial<DiscountPayload>): Promise<AdminDiscount> {
  return authRequest(discountPath(id), { method: 'PATCH', body: changes })
}

export function deleteDiscount(id: number): Promise<void> {
  return authRequest(discountPath(id), { method: 'DELETE' })
}
