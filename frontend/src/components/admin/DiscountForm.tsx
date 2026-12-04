import { useState, type ChangeEvent, type FormEvent } from 'react'
import type { AdminDiscount, DiscountPayload } from '../../types/adminDiscounts'
import { hasErrors, type FormErrors } from '../../utils/authForms'
import {
  toDiscountPayload,
  toDiscountValues,
  validateDiscount,
  type DiscountField,
} from '../../utils/discountForm'
import { formFeedback } from '../../utils/productForm'
import { FormAlert } from '../auth/AuthCard'
import { FormField } from '../ui/FormField'
import { SelectField } from '../ui/SelectField'

interface DiscountFormProps {
  /** Code being edited; omit it to add a new one. */
  discount?: AdminDiscount
  /** Adds the code (all fields) or saves the edited fields. A rejected ApiError is shown in the form. */
  onSubmit: (payload: DiscountPayload, changes: Partial<DiscountPayload>) => Promise<AdminDiscount>
}

export function DiscountForm({ discount, onSubmit }: DiscountFormProps) {
  const [initial, setInitial] = useState(() => toDiscountValues(discount))
  const [values, setValues] = useState(initial)
  const [errors, setErrors] = useState<FormErrors<DiscountField>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [message, setMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function handleChange(event: ChangeEvent<HTMLInputElement | HTMLSelectElement>) {
    const { target } = event
    const { name } = target
    const value = target instanceof HTMLInputElement && target.type === 'checkbox' ? target.checked : target.value
    setValues((current) => ({ ...current, [name]: value }))
    setErrors((current) => ({ ...current, [name]: undefined }))
    setMessage('')
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    setMessage('')

    const clientErrors = validateDiscount(values)
    setErrors(clientErrors)
    if (hasErrors(clientErrors)) {
      setFormError('Please correct the highlighted fields.')
      return
    }
    const edited = (Object.keys(values) as DiscountField[]).filter((name) => values[name] !== initial[name])
    if (discount && edited.length === 0) {
      setMessage('There is nothing to save.')
      return
    }

    setSubmitting(true)
    try {
      const payload = toDiscountPayload(values)
      const changes = Object.fromEntries(edited.map((name) => [name, payload[name]]))
      const saved = toDiscountValues(await onSubmit(payload, changes))
      setInitial(saved)
      setValues(saved)
      setMessage('The discount code was saved.')
    } catch (error) {
      const feedback = formFeedback<DiscountField>(error)
      setErrors(feedback.fields)
      setFormError(feedback.message ?? 'Please correct the highlighted fields.')
    } finally {
      setSubmitting(false)
    }
  }

  function field<Name extends Exclude<DiscountField, 'is_active'>>(name: Name) {
    return { id: `discount-${name}`, name, value: values[name], error: errors[name], onChange: handleChange }
  }

  return (
    <form noValidate onSubmit={handleSubmit}>
      <div className="grid gap-5 sm:grid-cols-2">
        <FormField
          {...field('code')}
          label="Code"
          className="sm:col-span-2"
          maxLength={50}
          autoComplete="off"
          spellCheck={false}
          readOnly={discount !== undefined}
          hint={
            discount
              ? 'The code cannot be changed. Add a new one instead.'
              : 'Letters, digits, hyphens and underscores. Capital letters and spaces do not matter.'
          }
        />
        <SelectField {...field('type')} label="Type">
          <option value="percentage">Percentage</option>
          <option value="fixed">Fixed amount</option>
        </SelectField>
        <FormField
          {...field('value')}
          label={values.type === 'percentage' ? 'Value, in %' : 'Value, in lei'}
          inputMode="decimal"
          autoComplete="off"
        />
        <FormField {...field('expires_at')} label="Valid until" type="datetime-local" hint="Romanian time." />
        <FormField
          {...field('max_uses')}
          label="Maximum uses"
          inputMode="numeric"
          autoComplete="off"
          hint="Paid orders, from all customers together."
        />
        <label className="flex items-center gap-3 text-sm sm:col-span-2">
          <input
            type="checkbox"
            name="is_active"
            checked={values.is_active}
            onChange={handleChange}
            className="h-4 w-4 accent-burgundy"
          />
          Customers can use this code
        </label>
      </div>

      <div className="mt-8">
        {formError && <FormAlert>{formError}</FormAlert>}
        {message && (
          <p role="status" className="mb-6 border border-champagne px-4 py-3 text-sm">
            {message}
          </p>
        )}
        <button type="submit" className="btn-primary w-full sm:w-auto" disabled={submitting}>
          {submitting ? 'Saving…' : discount ? 'Save discount code' : 'Add discount code'}
        </button>
      </div>
    </form>
  )
}
