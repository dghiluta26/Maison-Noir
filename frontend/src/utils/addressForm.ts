/**
 * Client-side rules for the address form. They mirror
 * docs/api/addresses-delivery.md; the backend validates again.
 */
import type { Address, AddressFormValues } from '../types/address'
import type { FormErrors } from './authForms'

export type AddressField = keyof AddressFormValues

/** Same limits as the API. */
export const ADDRESS_MAX_LENGTH: Record<AddressField, number> = {
  label: 50,
  full_name: 150,
  phone: 20,
  street: 200,
  street_line2: 200,
  city: 100,
  county: 100,
  postal_code: 6,
}

const PHONE_PATTERN = /^\+?[0-9 ]{9,19}$/
const POSTAL_CODE_PATTERN = /^[0-9]{6}$/

/** Form values for editing `address`, or an empty form. */
export function toAddressFormValues(address?: Address): AddressFormValues {
  return {
    label: address?.label ?? '',
    full_name: address?.full_name ?? '',
    phone: address?.phone ?? '',
    street: address?.street ?? '',
    street_line2: address?.street_line2 ?? '',
    city: address?.city ?? '',
    county: address?.county ?? '',
    postal_code: address?.postal_code ?? '',
  }
}

export function trimAddress(values: AddressFormValues): AddressFormValues {
  return Object.fromEntries(
    Object.entries(values).map(([field, value]: [string, string]) => [field, value.trim()]),
  ) as unknown as AddressFormValues
}

/** Expects trimmed values. */
export function validateAddress(values: AddressFormValues): FormErrors<AddressField> {
  const errors: FormErrors<AddressField> = {}
  if (!values.full_name) errors.full_name = "Please enter the recipient's full name."
  if (!PHONE_PATTERN.test(values.phone)) errors.phone = 'Enter a valid phone number, e.g. +40 712 345 678.'
  if (!values.street) errors.street = 'Please enter the street and number.'
  if (!values.city) errors.city = 'Please enter the city.'
  if (!values.county) errors.county = 'Please enter the county.'
  if (!POSTAL_CODE_PATTERN.test(values.postal_code)) errors.postal_code = 'Enter exactly 6 digits.'
  return errors
}
