import { useState, type ChangeEvent, type FormEvent } from 'react'
import type { AdminCategory, AdminCollection, AdminProduct, ProductPayload } from '../../types/adminCatalog'
import { hasErrors, type FormErrors } from '../../utils/authForms'
import {
  changedFields,
  formFeedback,
  toProductPayload,
  toProductValues,
  validateProduct,
  type ProductField,
} from '../../utils/productForm'
import { FormAlert } from '../auth/AuthCard'
import { FormField } from '../ui/FormField'
import { SelectField } from '../ui/SelectField'
import { TextAreaField } from '../ui/TextAreaField'

interface ProductFormProps {
  /** Product being edited; omit it to add a new one. */
  product?: AdminProduct
  /** Category or collection (slug) chosen in advance for a new product. */
  preset?: { category?: string; collection?: string }
  categories: AdminCategory[]
  collections: AdminCollection[]
  /** Adds the product (all fields) or saves the edited fields. A rejected ApiError is shown in the form. */
  onSubmit: (payload: ProductPayload, changes: Partial<ProductPayload>) => Promise<AdminProduct>
}

type TextField = Exclude<ProductField, 'is_active'>

const DETAILS: { name: TextField; label: string; maxLength?: number; long?: boolean }[] = [
  { name: 'description', label: 'Description', long: true },
  { name: 'tagline', label: 'Tagline', maxLength: 200 },
  { name: 'size', label: 'Size', maxLength: 50 },
  { name: 'burn_time', label: 'Burn time or duration', maxLength: 100 },
  { name: 'edition', label: 'Edition', maxLength: 100 },
  { name: 'notes_top', label: 'Top notes', maxLength: 200 },
  { name: 'notes_heart', label: 'Heart notes', maxLength: 200 },
  { name: 'notes_base', label: 'Base notes', maxLength: 200 },
  { name: 'includes', label: 'What is in the box', long: true },
  { name: 'materials', label: 'Materials', long: true },
  { name: 'ritual', label: 'Ritual', long: true },
]

export function ProductForm({ product, preset, categories, collections, onSubmit }: ProductFormProps) {
  const [initial, setInitial] = useState(() => ({ ...toProductValues(product), ...preset }))
  const [values, setValues] = useState(initial)
  const [errors, setErrors] = useState<FormErrors<ProductField>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [message, setMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function handleChange(event: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) {
    const { name, value } = event.target
    setValues((current) => ({ ...current, [name]: value }))
    setErrors((current) => ({ ...current, [name]: undefined }))
    setMessage('')
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    setMessage('')

    const clientErrors = validateProduct(values)
    setErrors(clientErrors)
    if (hasErrors(clientErrors)) {
      setFormError('Please correct the highlighted fields.')
      return
    }
    const changes = changedFields(initial, values)
    if (product && !hasErrors(changes)) {
      setMessage('There is nothing to save.')
      return
    }

    setSubmitting(true)
    try {
      const saved = toProductValues(await onSubmit(toProductPayload(values), changes))
      setInitial(saved)
      setValues(saved)
      setMessage('The product was saved.')
    } catch (error) {
      const feedback = formFeedback<ProductField>(error)
      setErrors(feedback.fields)
      setFormError(feedback.message ?? 'Please correct the highlighted fields.')
    } finally {
      setSubmitting(false)
    }
  }

  function field(name: TextField) {
    return { id: `product-${name}`, name, value: values[name], onChange: handleChange, error: errors[name] }
  }

  return (
    <form noValidate onSubmit={handleSubmit}>
      <div className="grid gap-5 sm:grid-cols-2">
        <FormField label="Name" maxLength={200} className="sm:col-span-2" {...field('name')} />
        <FormField label="Product code (SKU)" maxLength={20} {...field('sku')} />
        <FormField label="Price in lei" inputMode="decimal" {...field('price')} />
        <SelectField label="Category" {...field('category')}>
          <option value="">Choose a category</option>
          {categories.map(({ slug, name }) => (
            <option key={slug} value={slug}>
              {name}
            </option>
          ))}
        </SelectField>
        <SelectField label="Collection" {...field('collection')}>
          <option value="">Choose a collection</option>
          {collections.map(({ slug, name }) => (
            <option key={slug} value={slug}>
              {name}
            </option>
          ))}
        </SelectField>
        <FormField
          label="Stock"
          inputMode="numeric"
          hint="Not below the units reserved by customers who are paying."
          {...field('stock_quantity')}
        />
        <label className="flex items-center gap-3 text-sm sm:mt-8 sm:self-start">
          <input
            type="checkbox"
            checked={values.is_active}
            onChange={(event) => {
              const { checked } = event.target
              setValues((current) => ({ ...current, is_active: checked }))
              setMessage('')
            }}
            className="h-4 w-4 accent-burgundy"
          />
          Active: visible in the store
        </label>

        {DETAILS.map(({ name, label, maxLength, long }) =>
          long ? (
            <TextAreaField key={name} label={label} className="sm:col-span-2" {...field(name)} />
          ) : (
            <FormField key={name} label={label} maxLength={maxLength} {...field(name)} />
          ),
        )}
      </div>

      <div className="mt-8">
        {formError && <FormAlert>{formError}</FormAlert>}
        {message && (
          <p role="status" className="mb-6 border border-champagne px-4 py-3 text-sm">
            {message}
          </p>
        )}
        <button type="submit" className="btn-primary w-full sm:w-auto" disabled={submitting}>
          {submitting ? 'Saving…' : product ? 'Save product' : 'Add product'}
        </button>
      </div>
    </form>
  )
}
