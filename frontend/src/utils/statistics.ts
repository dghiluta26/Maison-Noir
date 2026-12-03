import type { StatisticsItem, StatisticsOrder } from '../types/adminStatistics'
import { ORDER_STATE_LABEL, type OrderState } from './orders'

export interface ChartRow {
  key: string
  label: string
  value: number
}

export interface DailySales {
  date: Date
  /** In bani (1/100 lei), so that sums are exact. */
  earned: number
  orders: number
}

export interface ProductSales {
  sku: string
  name: string
  quantity: number
  /** In bani. */
  earned: number
  product: StatisticsItem['product']
}

export interface Statistics {
  /** Money is in bani. */
  earned: number
  paidOrders: number
  averageOrder: number
  productsSold: number
  refunded: number
  daily: DailySales[]
  states: ChartRow[]
  topProducts: ProductSales[]
  categories: ChartRow[]
  collections: ChartRow[]
}

const STATES: OrderState[] = ['new', 'paid', 'shipped', 'delivered', 'cancelled', 'refund_pending', 'refunded']
const TOP = 5

function toBani(amount: string): number {
  return Math.round(Number(amount) * 100)
}

function dayKey(date: Date): string {
  return `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`
}

function sum<Item>(items: Item[], value: (item: Item) => number): number {
  return items.reduce((total, item) => total + value(item), 0)
}

function unitsBy(items: StatisticsItem[], label: (item: StatisticsItem) => string): ChartRow[] {
  const units = new Map<string, number>()
  for (const item of items) units.set(label(item), (units.get(label(item)) ?? 0) + item.quantity)
  return [...units]
    .map(([name, value]) => ({ key: name, label: name, value }))
    .toSorted((a, b) => b.value - a.value || a.label.localeCompare(b.label))
}

/** The last `days` days, today included. Sales count on the day they were paid. */
export function calculateStatistics(orders: StatisticsOrder[], days: number, now = new Date()): Statistics {
  const daily: DailySales[] = Array.from({ length: days }, (_, index) => ({
    date: new Date(now.getFullYear(), now.getMonth(), now.getDate() - days + 1 + index),
    earned: 0,
    orders: 0,
  }))
  const byDay = new Map(daily.map((day) => [dayKey(day.date), day]))
  const inPeriod = (date: string) => byDay.has(dayKey(new Date(date)))

  const sales = orders.filter(({ paid_at }) => paid_at !== null && inPeriod(paid_at))
  for (const { paid_at, total } of sales) {
    const day = byDay.get(dayKey(new Date(paid_at ?? '')))
    if (!day) continue
    day.earned += toBani(total)
    day.orders += 1
  }

  const items = sales.flatMap((order) => order.items)
  const products = new Map<string, ProductSales>()
  for (const { sku, name, quantity, line_total, product } of items) {
    const entry = products.get(sku) ?? { sku, name, quantity: 0, earned: 0, product }
    entry.quantity += quantity
    entry.earned += toBani(line_total)
    products.set(sku, entry)
  }

  const created = orders.filter(({ created_at }) => inPeriod(created_at))
  const earned = sum(sales, ({ total }) => toBani(total))
  return {
    earned,
    paidOrders: sales.length,
    averageOrder: sales.length ? Math.round(earned / sales.length) : 0,
    productsSold: sum(items, ({ quantity }) => quantity),
    refunded: sum(
      created.filter(({ payment_status }) => payment_status === 'refunded'),
      ({ total }) => toBani(total),
    ),
    daily,
    states: STATES.map((state) => ({
      key: state,
      label: ORDER_STATE_LABEL[state],
      value: created.filter((order) => order.state === state).length,
    })),
    topProducts: [...products.values()]
      .toSorted((a, b) => b.quantity - a.quantity || b.earned - a.earned)
      .slice(0, TOP),
    categories: unitsBy(items, ({ product }) => product?.category ?? 'Other'),
    collections: unitsBy(items, ({ product }) => product?.collection ?? 'Other').slice(0, TOP),
  }
}

export function formatBani(bani: number): string {
  const lei = bani / 100
  const digits = Number.isInteger(lei) ? 0 : 2
  return `${lei.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })} lei`
}

/** The first round number (1, 2 or 5 times a power of ten) that is not below `value`. */
export function roundMaximum(value: number): number {
  if (value <= 0) return 1
  const power = 10 ** Math.floor(Math.log10(value))
  return ([1, 2, 5].find((step) => step * power >= value) ?? 10) * power
}
