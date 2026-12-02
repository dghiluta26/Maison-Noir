import { useId, useState, type ChangeEvent, type FormEvent } from 'react'
import { ApiError } from '../../services/errors'
import type { Address, AddressPayload } from '../../types/address'
import {
  ADDRESS_MAX_LENGTH,
  toAddressFormValues,
  trimAddress,
  validateAddress,
  type AddressField,
} from '../../utils/addressForm'
import { hasErrors, toFormFeedback, type FormErrors } from '../../utils/authForms'
import { FormAlert } from '../auth/AuthCard'
import { FormField } from '../ui/FormField'

interface AddressFormProps {
  /** Address being edited; omit it to add a new one. */
  address?: Address
  /** Saves the address. A rejected ApiError is shown in the form. */
  onSubmit: (payload: AddressPayload) => Promise<void>
  onCancel?: () => void
  submitLabel?: string
}

const FIELDS: { name: AddressField; label: string; autoComplete: string; wide?: boolean; type?: string; hint?: string }[] = [
  { name: 'label', label: 'Address name (optional)', autoComplete: 'off', wide: true, hint: 'For example Home or Office.' },
  { name: 'full_name', label: 'Full name', autoComplete: 'name' },
  { name: 'phone', label: 'Phone', autoComplete: 'tel', type: 'tel' },
  { name: 'street', label: 'Street and number', autoComplete: 'address-line1', wide: true },
  { name: 'street_line2', label: 'Building, apartment (optional)', autoComplete: 'address-line2', wide: true },
  { name: 'city', label: 'City', autoComplete: 'address-level2' },
  { name: 'county', label: 'County', autoComplete: 'address-level1' },
  { name: 'postal_code', label: 'Postal code', autoComplete: 'postal-code' },
]

/** Add / edit form for a delivery address in Romania. Used in the account and at checkout. */
export function AddressForm({ address, onSubmit, onCancel, submitLabel = 'Save address' }: AddressFormProps) {
  const formId = useId()
  const [values, setValues] = useState(() => toAddressFormValues(address))
  const [makeDefault, setMakeDefault] = useState(false)
  const [errors, setErrors] = useState<FormErrors<AddressField>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    const field = event.target.name as AddressField
    const { value } = event.target
    setValues((current) => ({ ...current, [field]: value }))
    setErrors((current) => ({ ...current, [field]: undefined }))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)

    const trimmed = trimAddress(values)
    const clientErrors = validateAddress(trimmed)
    setErrors(clientErrors)
    if (hasErrors(clientErrors)) return

    setSubmitting(true)
    try {
      await onSubmit({ ...trimmed, make_default: makeDefault })
    } catch (error) {
      const feedback = toFormFeedback<AddressField>(error)
      setErrors(feedback.fields)
      setFormError(errorMessage(error) ?? feedback.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form noValidate onSubmit={handleSubmit}>
      {formError && <FormAlert>{formError}</FormAlert>}

      <div className="grid gap-5 sm:grid-cols-2">
        {FIELDS.map(({ name, label, autoComplete, wide, type = 'text', hint }) => (
          <FormField
            key={name}
            id={`${formId}-${name}`}
            name={name}
            label={label}
            type={type}
            inputMode={name === 'postal_code' ? 'numeric' : undefined}
            autoComplete={autoComplete}
            maxLength={ADDRESS_MAX_LENGTH[name]}
            hint={hint}
            value={values[name]}
            onChange={handleChange}
            error={errors[name]}
            className={wide ? 'sm:col-span-2' : undefined}
          />
        ))}
      </div>

      {!address?.is_default && (
        <label className="mt-5 flex items-center gap-3 text-sm">
          <input
            type="checkbox"
            checked={makeDefault}
            onChange={(event) => setMakeDefault(event.target.checked)}
            className="h-4 w-4 accent-burgundy"
          />
          Use as my default address
        </label>
      )}

      <div className="mt-8 flex flex-col gap-3 sm:flex-row">
        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? 'Saving…' : submitLabel}
        </button>
        {onCancel && (
          <button type="button" className="btn-outline" onClick={onCancel} disabled={submitting}>
            Cancel
          </button>
        )}
      </div>
    </form>
  )
}

/** Errors about the whole address rather than one field, e.g. the limit of 10 addresses. */
function errorMessage(error: unknown): string | null {
  if (!(error instanceof ApiError)) return null
  if (error.status === 404) return 'This address no longer exists.'
  return error.status === 400 ? (error.fieldErrors.detail?.[0] ?? null) : null
}
