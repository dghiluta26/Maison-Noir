/** Saved delivery address types (contract: docs/api/addresses-delivery.md). */

/** Fields the customer edits. Optional texts are "". */
export interface AddressFormValues {
  label: string
  full_name: string
  phone: string
  street: string
  street_line2: string
  city: string
  county: string
  postal_code: string
}

export interface Address extends AddressFormValues {
  id: number
  /** Always "RO" (Romania only). */
  country: string
  is_default: boolean
  created_at: string
  updated_at: string
}

export interface AddressPayload extends AddressFormValues {
  /** True makes this the default address. */
  make_default: boolean
}
