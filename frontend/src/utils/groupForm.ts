import type { AdminCategory, AdminCollection, CollectionPayload } from '../types/adminCatalog'
import type { FormErrors } from './authForms'

/** The form of a category shows only some of these fields. */
export type GroupField = keyof CollectionPayload
export type GroupFormValues = Record<GroupField, string>

export function toGroupValues(group?: AdminCategory | AdminCollection): GroupFormValues {
  const collection: Partial<AdminCollection> = group ?? {}
  return {
    name: collection.name ?? '',
    description: collection.description ?? '',
    sort_order: String(collection.sort_order ?? 0),
    tagline: collection.tagline ?? '',
    story: collection.story ?? '',
    launch_year: String(collection.launch_year ?? ''),
  }
}

/** The server checks again. */
export function validateGroup(values: GroupFormValues): FormErrors<GroupField> {
  const errors: FormErrors<GroupField> = {}
  const order = values.sort_order.trim()
  const year = values.launch_year.trim()
  if (!values.name.trim()) errors.name = 'Please enter the name.'
  if (!/^\d{1,5}$/.test(order) || Number(order) > 32767) errors.sort_order = 'Enter a whole number, 0 or more.'
  if (year && !/^20\d\d$|^2100$/.test(year)) errors.launch_year = 'Enter a year from 2000 to 2100.'
  return errors
}

export function toGroupPayload(values: GroupFormValues): CollectionPayload {
  return {
    name: values.name.trim(),
    description: values.description.trim(),
    sort_order: Number(values.sort_order),
    tagline: values.tagline.trim(),
    story: values.story.trim(),
    launch_year: values.launch_year.trim() ? Number(values.launch_year) : null,
  }
}

/** Only the given fields of the payload. */
export function pickFields(payload: CollectionPayload, fields: GroupField[]): Partial<CollectionPayload> {
  return Object.fromEntries(fields.map((field) => [field, payload[field]]))
}
