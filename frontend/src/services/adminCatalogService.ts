/**
 * Admin catalogue service: the ONLY place the administration reads and changes the catalogue.
 *
 *   GET/POST          /api/admin/products/                 ?search= &is_active= &page=
 *   GET/PATCH/DELETE  /api/admin/products/{slug}/
 *   POST              /api/admin/products/{slug}/images/   multipart
 *   PATCH/DELETE      /api/admin/products/{slug}/images/{id}/
 *   GET               /api/admin/categories/  and  /api/admin/collections/
 *
 * The server allows only administrators (403).
 */
import type {
  AdminCategory,
  AdminCollection,
  AdminProduct,
  AdminProductQuery,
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

export function getAdminCategories(): Promise<AdminCategory[]> {
  return authRequest('/admin/categories/')
}

export function getAdminCollections(): Promise<AdminCollection[]> {
  return authRequest('/admin/collections/')
}
