import type { AdminDiscount, DiscountPayload } from '../types/adminDiscounts'
import type { FormErrors } from './authForms'
import { formatPrice } from './format'

export type DiscountField = keyof DiscountPayload

/** Every field as the form holds it: text, except the active flag. */
export type DiscountFormValues = Record<Exclude<DiscountField, 'is_active'>, string> & { is_active: boolean }

export function toDiscountValues(discount?: AdminDiscount): DiscountFormValues {
  return {
    code: discount?.code ?? '',
    type: discount?.type ?? 'percentage',
    value: discount ? String(Number(discount.value)) : '',
    // The server sends its own local time: "2026-12-31T23:59:00+02:00".
    expires_at: discount?.expires_at.slice(0, 16) ?? '',
    max_uses: discount ? String(discount.max_uses) : '',
    is_active: discount?.is_active ?? true,
  }
}

/** "noir 10" is saved as "NOIR10", as on the server. */
function normalizeCode(code: string): string {
  return code.replace(/\s+/g, '').toUpperCase()
}

/** The server checks again. */
export function validateDiscount(values: DiscountFormValues): FormErrors<DiscountField> {
  const errors: FormErrors<DiscountField> = {}
  if (!/^[A-Z0-9_-]{3,30}$/.test(normalizeCode(values.code))) {
    errors.code = 'Use 3 to 30 letters, digits, hyphens or underscores.'
  }
  const value = values.value.trim().replace(',', '.')
  if (!/^\d{1,8}(\.\d{1,2})?$/.test(value) || Number(value) === 0) {
    errors.value = 'Enter a number above 0, such as 10 or 49.50.'
  } else if (values.type === 'percentage' && Number(value) > 100) {
    errors.value = 'A percentage is at most 100.'
  }
  if (!values.expires_at) errors.expires_at = 'Choose a date and time.'
  if (!/^[1-9]\d{0,8}$/.test(values.max_uses.trim())) errors.max_uses = 'Enter a whole number, 1 or more.'
  return errors
}

export function toDiscountPayload(values: DiscountFormValues): DiscountPayload {
  return {
    code: normalizeCode(values.code),
    type: values.type === 'fixed' ? 'fixed' : 'percentage',
    value: values.value.trim().replace(',', '.'),
    expires_at: values.expires_at,
    max_uses: Number(values.max_uses),
    is_active: values.is_active,
  }
}

export const DISCOUNT_STATE_LABEL: Record<AdminDiscount['state'], string> = {
  active: 'Active',
  inactive: 'Deactivated',
  expired: 'Expired',
  used_up: 'Used up',
}

/** "10%" or "100 lei". */
export function formatDiscount(discount: Pick<AdminDiscount, 'type' | 'value'>): string {
  return discount.type === 'percentage' ? `${Number(discount.value)}%` : formatPrice(discount.value)
}

const expiryLabel = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  timeZone: 'Europe/Bucharest',
})

/** "31 Dec 2026, 23:59", in the store's time. */
export function formatExpiry(date: string): string {
  return expiryLabel.format(new Date(date))
}
