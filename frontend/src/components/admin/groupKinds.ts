import {
  createCategory,
  createCollection,
  deleteCategory,
  deleteCollection,
  getAdminCategories,
  getAdminCategory,
  getAdminCollection,
  getAdminCollections,
  updateCategory,
  updateCollection,
} from '../../services/adminCatalogService'
import type { AdminCategory, AdminCollection, CollectionPayload } from '../../types/adminCatalog'
import type { GroupField } from '../../utils/groupForm'

export type AdminGroup = AdminCategory | AdminCollection

/** What differs between the category and the collection pages. */
export interface GroupKind {
  path: string
  title: string
  singular: string
  fields: GroupField[]
  /** Field of a product that holds this group. */
  productField: 'category' | 'collection'
  list: () => Promise<AdminGroup[]>
  get: (slug: string) => Promise<AdminGroup>
  create: (payload: CollectionPayload) => Promise<AdminGroup>
  update: (slug: string, changes: Partial<CollectionPayload>) => Promise<AdminGroup>
  remove: (slug: string) => Promise<void>
}

export const CATEGORIES: GroupKind = {
  path: '/admin/categories',
  title: 'Categories',
  singular: 'category',
  fields: ['name', 'sort_order', 'description'],
  productField: 'category',
  list: getAdminCategories,
  get: getAdminCategory,
  create: ({ name, description, sort_order }) => createCategory({ name, description, sort_order }),
  update: updateCategory,
  remove: deleteCategory,
}

export const COLLECTIONS: GroupKind = {
  path: '/admin/collections',
  title: 'Collections',
  singular: 'collection',
  fields: ['name', 'sort_order', 'launch_year', 'tagline', 'description', 'story'],
  productField: 'collection',
  list: getAdminCollections,
  get: getAdminCollection,
  create: createCollection,
  update: updateCollection,
  remove: deleteCollection,
}
