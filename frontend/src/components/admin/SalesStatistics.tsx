import { useState } from 'react'
import { useAsync } from '../../hooks/useAsync'
import { getStatisticsOrders } from '../../services/adminStatisticsService'
import { isUnauthorized } from '../../services/errors'
import type { StatisticsOrder } from '../../types/adminStatistics'
import { calculateStatistics, formatBani } from '../../utils/statistics'
import { Panel } from '../ui/Panel'
import { AdminError, AdminLoading } from './AdminStates'
import { BarList } from './charts/BarList'
import { DailySalesChart } from './charts/DailySalesChart'
import { TopProducts } from './charts/TopProducts'

const PERIODS = [7, 30, 90]
const PRODUCT_UNIT: [string, string] = ['product', 'products']

/** Sales and orders of the last days. Refunded and unpaid orders do not count as sales. */
export function SalesStatistics() {
  const orders = useAsync(getStatisticsOrders, [])

  if (orders.status === 'loading') return <AdminLoading label="Loading the statistics…" />
  if (orders.status === 'error') {
    // 401: <RequireAuth> redirects to the sign-in page.
    if (isUnauthorized(orders.error)) return null
    return <AdminError title="We couldn't load the statistics" onRetry={orders.retry} />
  }
  return <StatisticsPanels orders={orders.data} />
}

function StatisticsPanels({ orders }: { orders: StatisticsOrder[] }) {
  const [days, setDays] = useState(30)
  const statistics = calculateStatistics(orders, days)
  const figures = [
    { label: 'Money earned', value: formatBani(statistics.earned) },
    { label: 'Paid orders', value: String(statistics.paidOrders) },
    { label: 'Average order', value: formatBani(statistics.averageOrder) },
    { label: 'Products sold', value: String(statistics.productsSold) },
    { label: 'Refunded', value: formatBani(statistics.refunded) },
  ]
  const noSales = <p className="text-sm text-espresso-soft">No sales in this period.</p>

  return (
    <section aria-labelledby="statistics-title" className="mt-14">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <h2 id="statistics-title" className="text-3xl">
          Statistics
        </h2>
        <div role="group" aria-label="Period" className="flex border border-line bg-ivory">
          {PERIODS.map((period) => (
            <button
              key={period}
              type="button"
              aria-pressed={period === days}
              onClick={() => setDays(period)}
              className={`cursor-pointer px-4 py-2 text-xs font-semibold ${
                period === days ? 'bg-espresso text-ivory' : 'hover:text-burgundy'
              }`}
            >
              {period} days
            </button>
          ))}
        </div>
      </div>

      <dl className="mt-6 grid grid-cols-2 gap-4 lg:grid-cols-3 2xl:grid-cols-5">
        {figures.map(({ label, value }) => (
          <div key={label} className="border border-line bg-ivory p-5 first:col-span-2 lg:first:col-span-1">
            <dt className="text-xs text-espresso-soft">{label}</dt>
            <dd className="mt-2 text-xl font-semibold break-words sm:text-2xl">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-xs text-espresso-soft">
        Money earned includes delivery. Refunded, cancelled and unpaid orders are not counted as sales.
      </p>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <div className="min-w-0 xl:col-span-2">
          <Panel title="Money earned per day, in lei">
            <DailySalesChart days={statistics.daily} />
          </Panel>
        </div>
        <div className="flex min-w-0 flex-col gap-6 [&>section]:grow">
          <Panel title="Best-selling products">
            {statistics.topProducts.length > 0 ? <TopProducts products={statistics.topProducts} /> : noSales}
          </Panel>
          <Panel title="Products sold by category">
            {statistics.categories.length > 0 ? <BarList rows={statistics.categories} unit={PRODUCT_UNIT} /> : noSales}
          </Panel>
          <Panel title="Favourite collections">
            {statistics.collections.length > 0 ? <BarList rows={statistics.collections} unit={PRODUCT_UNIT} /> : noSales}
          </Panel>
        </div>
        {/* The two columns are always equally tall. */}
        <Panel title="Orders by status" fill>
          <BarList rows={statistics.states} unit={['order', 'orders']} fill />
        </Panel>
      </div>
    </section>
  )
}
