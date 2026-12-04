/**
 * Admin statistics service: GET /api/admin/dashboard/?from=&to=
 * Every sum and average is calculated by the server.
 */
import type { Period, SalesStatistics } from '../types/adminStatistics'
import { authRequest } from './authService'

export function getSalesStatistics({ from, to }: Period): Promise<SalesStatistics> {
  return authRequest<SalesStatistics>(`/admin/dashboard/?${new URLSearchParams({ from, to })}`)
}
