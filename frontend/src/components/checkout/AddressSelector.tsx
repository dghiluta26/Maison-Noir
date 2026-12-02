import { useId, useState } from 'react'
import type { Address, AddressPayload } from '../../types/address'
import { AddressForm } from '../address/AddressForm'

/** Same limit as the API. */
const MAX_ADDRESSES = 10

interface AddressSelectorProps {
  addresses: Address[]
  selectedId: number | null
  onSelect: (id: number) => void
  /** Saves and selects a new address. A rejected ApiError is shown in the form. */
  onCreate: (payload: AddressPayload) => Promise<void>
  disabled?: boolean
}

/** Delivery address step: choose a saved address or add one. */
export function AddressSelector({ addresses, selectedId, onSelect, onCreate, disabled }: AddressSelectorProps) {
  const name = useId()
  const [adding, setAdding] = useState(false)
  // A customer without addresses goes straight to the form.
  const showForm = adding || addresses.length === 0

  async function handleCreate(payload: AddressPayload) {
    await onCreate(payload)
    setAdding(false)
  }

  return (
    <div className="space-y-4">
      {addresses.length > 0 && (
        <fieldset disabled={disabled} className="space-y-3">
          <legend className="sr-only">Delivery address</legend>
          {addresses.map((address) => (
            <label
              key={address.id}
              className={`flex cursor-pointer items-start gap-4 border bg-ivory p-4 sm:p-5 ${
                address.id === selectedId ? 'border-burgundy' : 'border-line hover:border-espresso'
              }`}
            >
              <input
                type="radio"
                name={name}
                checked={address.id === selectedId}
                onChange={() => onSelect(address.id)}
                className="mt-1 h-4 w-4 shrink-0 accent-burgundy"
              />
              <span className="min-w-0 text-sm leading-relaxed break-words">
                <span className="font-semibold">{address.label || address.full_name}</span>
                {address.is_default && <span className="ml-2 text-xs text-espresso-soft">(default)</span>}
                <span className="block text-espresso-soft">
                  {address.label && `${address.full_name}, `}
                  {address.street}
                  {address.street_line2 && `, ${address.street_line2}`}
                </span>
                <span className="block text-espresso-soft">
                  {address.postal_code} {address.city}, {address.county}
                </span>
                <span className="block text-espresso-soft">{address.phone}</span>
              </span>
            </label>
          ))}
        </fieldset>
      )}

      {showForm ? (
        <div className="border border-line bg-ivory p-5 sm:p-8">
          <h3 className="mb-6 text-2xl">New address</h3>
          <AddressForm
            onSubmit={handleCreate}
            onCancel={addresses.length > 0 ? () => setAdding(false) : undefined}
            submitLabel="Save and use this address"
          />
        </div>
      ) : (
        addresses.length < MAX_ADDRESSES && (
          <button type="button" className="btn-outline" disabled={disabled} onClick={() => setAdding(true)}>
            Add a new address
          </button>
        )
      )}
    </div>
  )
}
