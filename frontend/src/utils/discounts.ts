import { ApiError } from '../services/errors'

/** Why the server refused the discount code, or null when the error is about something else. */
export function discountError(error: unknown): string | null {
  if (!(error instanceof ApiError)) return null
  if (error.code === 'nothing_to_pay') {
    return 'This code would leave nothing to pay, and free orders cannot be placed.'
  }
  return error.fieldErrors.discount_code?.[0] ?? null
}
