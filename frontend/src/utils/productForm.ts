import { ApiError } from '../services/errors'
import type { AdminProduct, ProductPayload } from '../types/adminCatalog'
import { toFormFeedback, type FormErrors } from './authForms'

export type ProductField = keyof ProductPayload

/** Every field as the form holds it: text, except the active flag. */
export type ProductFormValues = Record<Exclude<ProductField, 'is_active'>, string> & { is_active: boolean }

export function toProductValues(product?: AdminProduct): ProductFormValues {
  return {
    sku: product?.sku ?? '',
    name: product?.name ?? '',
    category: product?.category.slug ?? '',
    collection: product?.collection?.slug ?? '',
    price: product?.price ?? '',
    stock_quantity: String(product?.stock_quantity ?? 0),
    is_active: product?.is_active ?? true,
    description: product?.description ?? '',
    tagline: product?.tagline ?? '',
    size: product?.size ?? '',
    burn_time: product?.burn_time ?? '',
    includes: product?.includes ?? '',
    notes_top: product?.notes_top ?? '',
    notes_heart: product?.notes_heart ?? '',
    notes_base: product?.notes_base ?? '',
    materials: product?.materials ?? '',
    edition: product?.edition ?? '',
    ritual: product?.ritual ?? '',
  }
}

/** The server checks again. */
export function validateProduct(values: ProductFormValues): FormErrors<ProductField> {
  const errors: FormErrors<ProductField> = {}
  if (!values.sku.trim()) errors.sku = 'Please enter the product code.'
  if (!values.name.trim()) errors.name = 'Please enter the name.'
  if (!values.category) errors.category = 'Please choose a category.'
  if (!values.collection) errors.collection = 'Please choose a collection.'
  if (!/^\d{1,8}([.,]\d{1,2})?$/.test(values.price.trim())) errors.price = 'Enter a price such as 590 or 590.50.'
  if (!/^\d{1,9}$/.test(values.stock_quantity.trim())) errors.stock_quantity = 'Enter a whole number, 0 or more.'
  return errors
}

export function toProductPayload(values: ProductFormValues): ProductPayload {
  const trimmed = Object.fromEntries(
    Object.entries(values).map(([field, value]) => [field, typeof value === 'string' ? value.trim() : value]),
  ) as ProductFormValues
  return {
    ...trimmed,
    sku: trimmed.sku.toUpperCase(),
    price: trimmed.price.replace(',', '.'),
    stock_quantity: Number(trimmed.stock_quantity),
  }
}

/**
 * Only the fields the administrator edited. An unchanged stock is never sent back,
 * because a customer may have bought the product since the page was opened.
 */
export function changedFields(initial: ProductFormValues, values: ProductFormValues): Partial<ProductPayload> {
  const payload = toProductPayload(values)
  const edited = (Object.keys(values) as ProductField[]).filter((field) => values[field] !== initial[field])
  return Object.fromEntries(edited.map((field) => [field, payload[field]]))
}

/** Field messages (400) or one message for the whole form (409 and other errors). */
export function formFeedback<Field extends string>(
  error: unknown,
): { fields: FormErrors<Field>; message: string | null } {
  if (error instanceof ApiError && [403, 404, 409].includes(error.status)) {
    return { fields: {}, message: error.message }
  }
  const { fields, message } = toFormFeedback<string>(error)
  // The web address (slug) is made from the name, so its error belongs to the name field.
  if (fields.slug) fields.name ??= 'This name is already used. Please choose another one.'
  return { fields: fields as FormErrors<Field>, message }
}
