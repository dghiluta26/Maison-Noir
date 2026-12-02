/**
 * Address service: the ONLY place the UI talks to the saved addresses API
 * (docs/api/addresses-delivery.md). Every call needs a logged-in customer and
 * only reaches their own addresses. Failures are raised as ApiError.
 */
import type { Address, AddressPayload } from '../types/address'
import { authRequest } from './authService'

/** Own addresses, default first. */
export function getAddresses(): Promise<Address[]> {
  return authRequest<Address[]>('/addresses/')
}

export function createAddress(payload: AddressPayload): Promise<Address> {
  return authRequest<Address>('/addresses/', { method: 'POST', body: payload })
}

export function updateAddress(id: number, payload: AddressPayload): Promise<Address> {
  return authRequest<Address>(`/addresses/${id}/`, { method: 'PATCH', body: payload })
}

/** Deleting the default address makes the newest remaining one the default. */
export function deleteAddress(id: number): Promise<void> {
  return authRequest<void>(`/addresses/${id}/`, { method: 'DELETE' })
}

export function setDefaultAddress(id: number): Promise<Address> {
  return authRequest<Address>(`/addresses/${id}/default/`, { method: 'POST' })
}
