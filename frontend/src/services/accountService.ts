/**
 * Account service: the ONLY place the UI gets favourites from.
 *
 * PREVIEW: there is no favourites API yet (4.7), so this combines mock SKUs
 * (src/mocks/account.ts) with REAL products from the live catalogue API.
 */
import { MOCK_FAVOURITE_SKUS } from '../mocks/account'
import type { ProductSummary } from '../types/catalog'
import { getAllProducts } from './catalogService'

export async function getFavourites(): Promise<ProductSummary[]> {
  const products = await getAllProducts()
  const bySku = new Map(products.map((product) => [product.sku, product]))
  return MOCK_FAVOURITE_SKUS.flatMap((sku) => bySku.get(sku) ?? [])
}
