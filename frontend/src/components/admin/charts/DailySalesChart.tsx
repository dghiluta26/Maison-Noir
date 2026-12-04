import { useState, type PointerEvent } from 'react'
import type { DailySales } from '../../../types/adminStatistics'
import { formatPrice } from '../../../utils/format'
import { formatDay, roundMaximum } from '../../../utils/statistics'

function ordersLabel(count: number): string {
  return `${count} ${count === 1 ? 'order' : 'orders'}`
}

/** Columns with the money earned each day, and the same values as a table. */
export function DailySalesChart({ days }: { days: DailySales[] }) {
  const [active, setActive] = useState<number | null>(null)
  // The axis is in lei.
  const maximum = Math.max(10, roundMaximum(Math.max(...days.map(({ revenue }) => Number(revenue)))))
  // Two years: the labels of the axis need the year.
  const withYear = days[0].date.slice(0, 4) !== days[days.length - 1].date.slice(0, 4)
  const labels = [...new Set([0, Math.floor((days.length - 1) / 2), days.length - 1])]
  // Thin columns have no room for a gap.
  const gap = days.length > 100 ? '' : 'px-px'
  const shown = active === null ? undefined : days[active]
  const position = active === null ? 0 : ((active + 0.5) / days.length) * 100

  /** The day under the pointer; any height counts, so short columns are easy to reach. */
  function handlePointer(event: PointerEvent<HTMLDivElement>) {
    const { left, width } = event.currentTarget.getBoundingClientRect()
    const index = Math.floor(((event.clientX - left) / width) * days.length)
    setActive(Math.min(days.length - 1, Math.max(0, index)))
  }

  return (
    <div>
      <div aria-hidden="true" className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3">
        <div className="relative h-56 min-w-10 text-right text-xs text-espresso-soft tabular-nums">
          {[1, 0.5, 0].map((part) => (
            <span
              key={part}
              className="absolute right-0 -translate-y-1/2"
              style={{ top: `${(1 - part) * 100}%` }}
            >
              {(maximum * part).toLocaleString('en-US')}
            </span>
          ))}
        </div>
        <div
          className="relative h-56"
          onPointerMove={handlePointer}
          onPointerDown={handlePointer}
          onPointerLeave={() => setActive(null)}
        >
          {[0, 50, 100].map((top) => (
            <div key={top} className="absolute inset-x-0 h-px bg-line" style={{ top: `${top}%` }} />
          ))}
          <div className="absolute inset-0 flex items-end">
            {days.map(({ date, revenue }, index) => (
              <div
                key={date}
                className={`flex h-full min-w-0 flex-1 items-end justify-center ${gap} ${
                  index === active ? 'bg-champagne/25' : ''
                }`}
              >
                <div
                  className="w-full max-w-6 rounded-t bg-burgundy"
                  style={{ height: `${(Number(revenue) / maximum) * 100}%` }}
                />
              </div>
            ))}
          </div>
          {shown && (
            <div
              className="pointer-events-none absolute top-0 border border-line bg-ivory px-3 py-2 text-xs whitespace-nowrap shadow-sm"
              // Stays inside the chart: the left edge at the first day, the right edge at the last one.
              style={{ left: `${position}%`, transform: `translateX(-${position}%)` }}
            >
              <span className="block text-espresso-soft">{formatDay(shown.date)}</span>
              <span className="block font-semibold">{formatPrice(shown.revenue)}</span>
              <span className="block text-espresso-soft">{ordersLabel(shown.order_count)}</span>
            </div>
          )}
        </div>
        <div
          className={`col-start-2 mt-2 flex text-xs ${labels.length === 1 ? 'justify-center' : 'justify-between'} text-espresso-soft`}
        >
          {labels.map((index) => (
            <span key={index}>{formatDay(days[index].date, withYear)}</span>
          ))}
        </div>
      </div>

      <details className="mt-6 text-sm">
        <summary className="cursor-pointer text-xs text-burgundy hover:underline">Show as a table</summary>
        <div className="mt-3 max-h-72 overflow-y-auto">
          <table className="w-full text-left text-xs tabular-nums">
            <thead className="text-espresso-soft">
              <tr className="border-b border-line">
                <th className="py-2 font-semibold">Day</th>
                <th className="py-2 text-right font-semibold">Orders</th>
                <th className="py-2 text-right font-semibold">Money earned</th>
              </tr>
            </thead>
            <tbody>
              {days.map(({ date, revenue, order_count }) => (
                <tr key={date} className="border-b border-line">
                  <th scope="row" className="py-2 font-normal">
                    {formatDay(date)}
                  </th>
                  <td className="py-2 text-right">{order_count}</td>
                  <td className="py-2 text-right">{formatPrice(revenue)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  )
}
