import { useState, type ChangeEvent, type FormEvent } from 'react'
import type { CollectionPayload } from '../../types/adminCatalog'
import { hasErrors, type FormErrors } from '../../utils/authForms'
import {
  pickFields,
  toGroupPayload,
  toGroupValues,
  validateGroup,
  type GroupField,
} from '../../utils/groupForm'
import { formFeedback } from '../../utils/productForm'
import { FormAlert } from '../auth/AuthCard'
import { FormField } from '../ui/FormField'
import { TextAreaField } from '../ui/TextAreaField'
import type { AdminGroup, GroupKind } from './groupKinds'

interface GroupFormProps {
  kind: GroupKind
  /** Category or collection being edited; omit it to add a new one. */
  group?: AdminGroup
  /** Adds it (all fields) or saves the edited fields. A rejected ApiError is shown in the form. */
  onSubmit: (payload: CollectionPayload, changes: Partial<CollectionPayload>) => Promise<AdminGroup>
}

const FIELDS: Record<GroupField, { label: string; maxLength?: number; hint?: string; long?: boolean; number?: boolean }> = {
  name: { label: 'Name', maxLength: 100 },
  sort_order: { label: 'Position in lists', hint: 'Lower numbers are shown first.', number: true },
  launch_year: { label: 'Launch year', hint: 'Optional.', number: true },
  tagline: { label: 'Tagline', maxLength: 200 },
  description: { label: 'Description', long: true },
  story: { label: 'Story', long: true },
}

export function GroupForm({ kind, group, onSubmit }: GroupFormProps) {
  const [initial, setInitial] = useState(() => toGroupValues(group))
  const [values, setValues] = useState(initial)
  const [errors, setErrors] = useState<FormErrors<GroupField>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [message, setMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function handleChange(event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) {
    const { name, value } = event.target
    setValues((current) => ({ ...current, [name]: value }))
    setErrors((current) => ({ ...current, [name]: undefined }))
    setMessage('')
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    setMessage('')

    const clientErrors = validateGroup(values)
    setErrors(clientErrors)
    if (hasErrors(clientErrors)) {
      setFormError('Please correct the highlighted fields.')
      return
    }
    const edited = kind.fields.filter((name) => values[name] !== initial[name])
    if (group && edited.length === 0) {
      setMessage('There is nothing to save.')
      return
    }

    setSubmitting(true)
    try {
      const payload = toGroupPayload(values)
      const saved = toGroupValues(await onSubmit(payload, pickFields(payload, edited)))
      setInitial(saved)
      setValues(saved)
      setMessage(`The ${kind.singular} was saved.`)
    } catch (error) {
      const feedback = formFeedback<GroupField>(error)
      setErrors(feedback.fields)
      setFormError(feedback.message ?? 'Please correct the highlighted fields.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form noValidate onSubmit={handleSubmit}>
      <div className="grid gap-5 sm:grid-cols-2">
        {kind.fields.map((name) => {
          const { label, maxLength, hint, long, number } = FIELDS[name]
          const field = {
            id: `group-${name}`,
            name,
            label,
            maxLength,
            value: values[name],
            onChange: handleChange,
            error: errors[name],
          }
          if (long) return <TextAreaField key={name} className="sm:col-span-2" {...field} />
          return (
            <FormField
              key={name}
              hint={hint}
              inputMode={number ? 'numeric' : undefined}
              className={number ? undefined : 'sm:col-span-2'}
              {...field}
            />
          )
        })}
      </div>

      <div className="mt-8">
        {formError && <FormAlert>{formError}</FormAlert>}
        {message && (
          <p role="status" className="mb-6 border border-champagne px-4 py-3 text-sm">
            {message}
          </p>
        )}
        <button type="submit" className="btn-primary w-full sm:w-auto" disabled={submitting}>
          {submitting ? 'Saving…' : `${group ? 'Save' : 'Add'} ${kind.singular}`}
        </button>
      </div>
    </form>
  )
}
