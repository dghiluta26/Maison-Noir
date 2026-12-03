/**
 * Admin catalogue service: the ONLY place the administration reads and changes the catalogue.
 *
 *   GET/POST          /api/admin/products/                 ?search= &is_active= &page=
 *   GET/PATCH/DELETE  /api/admin/products/{slug}/
 *   POST              /api/admin/products/{slug}/images/   multipart
 *   PATCH/DELETE      /api/admin/products/{slug}/images/{id}/
 *   GET/POST          /api/admin/categories/               (the same routes for /collections/)
 *   GET/PATCH/DELETE  /api/admin/categories/{slug}/
 *
 * The server allows only administrators (403).
 */
import type {
  AdminCategory,
  AdminCollection,
  AdminProduct,
  AdminProductQuery,
  CategoryPayload,
  CollectionPayload,
  ProductPayload,
} from '../types/adminCatalog'
import type { Paginated, ProductImage } from '../types/catalog'
import { authRequest } from './authService'

export const ADMIN_PRODUCTS_PAGE_SIZE = 20

function productPath(slug: string): string {
  return `/admin/products/${encodeURIComponent(slug)}/`
}

export function getAdminProducts(query: AdminProductQuery): Promise<Paginated<AdminProduct>> {
  const params = new URLSearchParams({ page_size: String(ADMIN_PRODUCTS_PAGE_SIZE) })
  for (const [name, value] of Object.entries(query)) {
    if (value) params.set(name, String(value))
  }
  return authRequest(`/admin/products/?${params}`)
}

/** Every product, page by page. The API has no category or collection filter. */
export async function getAllAdminProducts(): Promise<AdminProduct[]> {
  const products: AdminProduct[] = []
  for (let page = 1; ; page += 1) {
    const { results, next } = await authRequest<Paginated<AdminProduct>>(
      `/admin/products/?page_size=100&page=${page}`,
    )
    products.push(...results)
    if (!next) return products
  }
}

export function getAdminProduct(slug: string): Promise<AdminProduct> {
  return authRequest(productPath(slug))
}

export function createProduct(payload: ProductPayload): Promise<AdminProduct> {
  return authRequest('/admin/products/', { method: 'POST', body: payload })
}

/** Changes only the given fields. ApiError 409 when the stock would be below the reserved units. */
export function updateProduct(slug: string, changes: Partial<ProductPayload>): Promise<AdminProduct> {
  return authRequest(productPath(slug), { method: 'PATCH', body: changes })
}

/** True when it was deleted; false when it appears in orders and was deactivated instead. */
export async function deleteProduct(slug: string): Promise<boolean> {
  const result = await authRequest<{ deactivated: boolean } | undefined>(productPath(slug), { method: 'DELETE' })
  return !result?.deactivated
}

export function uploadProductImage(slug: string, file: File, altText: string): Promise<ProductImage> {
  const body = new FormData()
  body.append('image', file)
  body.append('alt_text', altText)
  return authRequest(`${productPath(slug)}images/`, { method: 'POST', body })
}

export function makeImagePrimary(slug: string, imageId: number): Promise<ProductImage> {
  return authRequest(`${productPath(slug)}images/${imageId}/`, { method: 'PATCH', body: { is_primary: true } })
}

export function deleteProductImage(slug: string, imageId: number): Promise<void> {
  return authRequest(`${productPath(slug)}images/${imageId}/`, { method: 'DELETE' })
}

/** The order used in the store. */
function inStoreOrder<Group extends AdminCategory>(groups: Group[]): Group[] {
  return groups.toSorted((a, b) => a.sort_order - b.sort_order || a.name.localeCompare(b.name))
}

export async function getAdminCategories(): Promise<AdminCategory[]> {
  return inStoreOrder(await authRequest<AdminCategory[]>('/admin/categories/'))
}

export async function getAdminCollections(): Promise<AdminCollection[]> {
  return inStoreOrder(await authRequest<AdminCollection[]>('/admin/collections/'))
}

function categoryPath(slug: string): string {
  return `/admin/categories/${encodeURIComponent(slug)}/`
}

export function getAdminCategory(slug: string): Promise<AdminCategory> {
  return authRequest(categoryPath(slug))
}

export function createCategory(payload: CategoryPayload): Promise<AdminCategory> {
  return authRequest('/admin/categories/', { method: 'POST', body: payload })
}

export function updateCategory(slug: string, changes: Partial<CategoryPayload>): Promise<AdminCategory> {
  return authRequest(categoryPath(slug), { method: 'PATCH', body: changes })
}

/** ApiError 409 while it still has products. */
export function deleteCategory(slug: string): Promise<void> {
  return authRequest(categoryPath(slug), { method: 'DELETE' })
}

function collectionPath(slug: string): string {
  return `/admin/collections/${encodeURIComponent(slug)}/`
}

export function getAdminCollection(slug: string): Promise<AdminCollection> {
  return authRequest(collectionPath(slug))
}

export function createCollection(payload: CollectionPayload): Promise<AdminCollection> {
  return authRequest('/admin/collections/', { method: 'POST', body: payload })
}

export function updateCollection(slug: string, changes: Partial<CollectionPayload>): Promise<AdminCollection> {
  return authRequest(collectionPath(slug), { method: 'PATCH', body: changes })
}

/** ApiError 409 while it still has products. */
export function deleteCollection(slug: string): Promise<void> {
  return authRequest(collectionPath(slug), { method: 'DELETE' })
}

/** Replaces the current picture, if there is one. */
export function uploadCollectionImage(slug: string, file: File): Promise<void> {
  const body = new FormData()
  body.append('image', file)
  return authRequest(collectionPath(slug), { method: 'PATCH', body })
}

export function removeCollectionImage(slug: string): Promise<void> {
  return authRequest(collectionPath(slug), { method: 'PATCH', body: { image: null } })
}
