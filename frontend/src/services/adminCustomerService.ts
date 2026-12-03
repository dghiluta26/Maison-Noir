/**
 * Admin customer service. Customers are read-only.
 *
 *   GET /api/admin/customers/   ?search= &page=
 *
 * The server allows only administrators (403).
 */
import type { AdminCustomer } from '../types/admin'
import type { Paginated } from '../types/catalog'
import { authRequest } from './authService'

export const ADMIN_CUSTOMERS_PAGE_SIZE = 20

export function getAdminCustomers(search: string, page: number): Promise<Paginated<AdminCustomer>> {
  const params = new URLSearchParams({ page_size: String(ADMIN_CUSTOMERS_PAGE_SIZE), page: String(page) })
  if (search) params.set('search', search)
  return authRequest(`/admin/customers/?${params}`)
}
