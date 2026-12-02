import { useRef, useState } from 'react'
import { useAsync } from '../../hooks/useAsync'
import {
  createAddress,
  deleteAddress,
  getAddresses,
  setDefaultAddress,
  updateAddress,
} from '../../services/addressService'
import { ApiError, isUnauthorized } from '../../services/errors'
import type { Address, AddressPayload } from '../../types/address'
import { AddressForm } from '../address/AddressForm'
import { StatusMessage } from '../ui/StatusMessage'

/** Same limit as the API. */
const MAX_ADDRESSES = 10

/** "Saved addresses" section of the account (live data). */
export function SavedAddresses({ userId }: { userId: number }) {
  const addresses = useAsync(() => getAddresses(), [userId])

  if (addresses.status === 'loading') return <AddressesSkeleton />

  if (addresses.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(addresses.error)) return null

    return (
      <StatusMessage
        role="alert"
        title="We couldn't load your addresses"
        action={
          <button type="button" className="btn-outline" onClick={addresses.retry}>
            Try again
          </button>
        }
      >
        Please check your connection and try again.
      </StatusMessage>
    )
  }

  return <AddressBook initial={addresses.data} onReload={addresses.retry} />
}

function AddressBook({ initial, onReload }: { initial: Address[]; onReload: () => void }) {
  const [addresses, setAddresses] = useState(initial)
  const [editing, setEditing] = useState<number | 'new' | null>(null)
  const [message, setMessage] = useState('')
  const headingRef = useRef<HTMLHeadingElement>(null)
  const full = addresses.length >= MAX_ADDRESSES

  /** The server decides the default and the order, so reload after every change. */
  async function finish(text: string) {
    setEditing(null)
    setMessage(text)
    headingRef.current?.focus()
    try {
      setAddresses(await getAddresses())
    } catch {
      // The change itself was saved; show the load error with "Try again".
      onReload()
    }
  }

  function startEditing(target: number | 'new') {
    setMessage('')
    setEditing(target)
  }

  async function handleCreate(payload: AddressPayload) {
    await createAddress(payload)
    await finish('Address added.')
  }

  async function handleUpdate(id: number, payload: AddressPayload) {
    await updateAddress(id, payload)
    await finish('Address updated.')
  }

  async function handleDelete(id: number) {
    await deleteAddress(id)
    await finish('Address deleted.')
  }

  async function handleSetDefault(id: number) {
    await setDefaultAddress(id)
    await finish('Default address updated.')
  }

  return (
    <section aria-labelledby="addresses-heading">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h2 id="addresses-heading" ref={headingRef} tabIndex={-1} className="text-3xl outline-none">
          Saved addresses
        </h2>
        {editing === null && addresses.length > 0 && (
          <button type="button" className="btn-primary" disabled={full} onClick={() => startEditing('new')}>
            Add address
          </button>
        )}
      </div>

      {full && (
        <p className="mt-3 text-sm text-espresso-soft">
          You can save at most {MAX_ADDRESSES} addresses. Delete one to add another.
        </p>
      )}
      <p role="status" className="mt-3 text-sm text-espresso-soft">
        {message}
      </p>

      {editing === 'new' && (
        <div className="mt-6 border border-line bg-ivory p-6 sm:p-8">
          <h3 className="mb-6 text-2xl">New address</h3>
          <AddressForm onSubmit={handleCreate} onCancel={() => setEditing(null)} />
        </div>
      )}

      {addresses.length === 0 && editing === null && (
        <StatusMessage
          title="No saved addresses yet"
          action={
            <button type="button" className="btn-primary" onClick={() => startEditing('new')}>
              Add address
            </button>
          }
        >
          Save a delivery address in Romania to make checkout faster.
        </StatusMessage>
      )}

      {addresses.length > 0 && (
        <ul className="mt-6 grid gap-6 md:grid-cols-2">
          {addresses.map((address) =>
            editing === address.id ? (
              <li key={address.id} className="border border-line bg-ivory p-6 sm:p-8 md:col-span-2">
                <h3 className="mb-6 text-2xl">Edit address</h3>
                <AddressForm
                  address={address}
                  onSubmit={(payload) => handleUpdate(address.id, payload)}
                  onCancel={() => setEditing(null)}
                />
              </li>
            ) : (
              <AddressCard
                key={address.id}
                address={address}
                disabled={editing !== null}
                onEdit={() => startEditing(address.id)}
                onDelete={() => handleDelete(address.id)}
                onSetDefault={() => handleSetDefault(address.id)}
              />
            ),
          )}
        </ul>
      )}
    </section>
  )
}

interface AddressCardProps {
  address: Address
  disabled: boolean
  onEdit: () => void
  onDelete: () => Promise<void>
  onSetDefault: () => Promise<void>
}

const ACTION_CLASS =
  'eyebrow border-b border-transparent pb-0.5 hover:border-burgundy hover:text-burgundy disabled:opacity-50'

function AddressCard({ address, disabled, onEdit, onDelete, onSetDefault }: AddressCardProps) {
  const [confirming, setConfirming] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const name = address.label || address.full_name
  const blocked = disabled || pending

  async function run(action: () => Promise<void>) {
    setPending(true)
    setError(null)
    try {
      await action()
    } catch (err) {
      const gone = err instanceof ApiError && err.status === 404
      setError(gone ? 'This address no longer exists. Please reload the page.' : 'Something went wrong. Please try again.')
    } finally {
      setPending(false)
      setConfirming(false)
    }
  }

  return (
    <li className="flex min-w-0 flex-col border border-line bg-ivory p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="min-w-0 text-xl break-words">{name}</h3>
        {address.is_default && (
          <span className="border border-champagne px-2 py-1 text-xs font-semibold tracking-[0.18em] text-espresso uppercase">
            Default
          </span>
        )}
      </div>

      <address className="mt-3 text-sm leading-relaxed break-words text-espresso-soft not-italic">
        {address.label && <p>{address.full_name}</p>}
        <p>{address.street}</p>
        {address.street_line2 && <p>{address.street_line2}</p>}
        <p>
          {address.postal_code} {address.city}, {address.county}
        </p>
        <p>Romania</p>
        <p>{address.phone}</p>
      </address>

      {error && (
        <p role="alert" className="mt-3 text-sm text-burgundy">
          {error}
        </p>
      )}

      <div className="mt-auto pt-5">
        {confirming ? (
          <div role="group" aria-label={`Delete ${name}`} className="flex flex-wrap items-center gap-x-6 gap-y-2">
            <p className="w-full text-sm">Delete this address?</p>
            <button type="button" className={ACTION_CLASS} disabled={blocked} onClick={() => void run(onDelete)}>
              {pending ? 'Deleting…' : 'Yes, delete'}
            </button>
            <button
              type="button"
              autoFocus
              className={ACTION_CLASS}
              disabled={pending}
              onClick={() => setConfirming(false)}
            >
              Keep address
            </button>
          </div>
        ) : (
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            <button type="button" className={ACTION_CLASS} disabled={blocked} onClick={onEdit}>
              Edit<span className="sr-only"> {name}</span>
            </button>
            <button type="button" className={ACTION_CLASS} disabled={blocked} onClick={() => setConfirming(true)}>
              Delete<span className="sr-only"> {name}</span>
            </button>
            {!address.is_default && (
              <button type="button" className={ACTION_CLASS} disabled={blocked} onClick={() => void run(onSetDefault)}>
                Set as default<span className="sr-only">: {name}</span>
              </button>
            )}
          </div>
        )}
      </div>
    </li>
  )
}

function AddressesSkeleton() {
  return (
    <div role="status" aria-label="Loading addresses" className="grid gap-6 md:grid-cols-2">
      {[0, 1].map((i) => (
        <div key={i} className="h-56 animate-pulse border border-line bg-ivory-deep/40" />
      ))}
    </div>
  )
}
