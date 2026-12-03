/**
 * Data for the statistics of the administration.
 *
 * There is no statistics endpoint yet, so the orders are read from the admin orders API.
 * Only this file changes when GET /api/admin/dashboard/ exists.
 */
import type { AdminOrderSummary } from '../types/admin'
import type { StatisticsOrder } from '../types/adminStatistics'
import type { Paginated } from '../types/catalog'
import { orderState } from '../utils/orders'
import { getAllAdminProducts } from './adminCatalogService'
import { getAdminOrder } from './adminOrderService'
import { authRequest } from './authService'

/** Order details requested at the same time. */
const BATCH_SIZE = 8

async function getAllOrders(): Promise<AdminOrderSummary[]> {
  const orders: AdminOrderSummary[] = []
  for (let page = 1; ; page += 1) {
    const { results, next } = await authRequest<Paginated<AdminOrderSummary>>(
      `/admin/orders/?page_size=100&page=${page}`,
    )
    orders.push(...results)
    if (!next) return orders
  }
}

export async function getStatisticsOrders(): Promise<StatisticsOrder[]> {
  const [orders, products] = await Promise.all([getAllOrders(), getAllAdminProducts()])
  const productBySku = new Map(products.map((product) => [product.sku, product]))

  async function toStatistics(order: AdminOrderSummary): Promise<StatisticsOrder> {
    const { created_at, payment_status, total } = order
    // As in the order list: the refunds are only known in the details.
    const base = { created_at, payment_status, total, state: orderState({ ...order, refunds: [] }) }
    // Only a sale that was kept counts as money earned and products sold.
    if (payment_status !== 'paid') return { ...base, paid_at: null, items: [] }

    const details = await getAdminOrder(order.number)
    return {
      ...base,
      paid_at: details.paid_at ?? created_at,
      items: details.items.map(({ sku, product_name, quantity, line_total }) => {
        const product = productBySku.get(sku)
        return {
          sku,
          name: product_name,
          quantity,
          line_total,
          product: product
            ? {
                slug: product.slug,
                category: product.category.name,
                collection: product.collection?.name ?? 'Other',
                image: product.primary_image,
              }
            : null,
        }
      }),
    }
  }

  const result: StatisticsOrder[] = []
  for (let start = 0; start < orders.length; start += BATCH_SIZE) {
    result.push(...(await Promise.all(orders.slice(start, start + BATCH_SIZE).map(toStatistics))))
  }
  return result
}
