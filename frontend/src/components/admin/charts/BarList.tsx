export interface BarListRow {
  key: string
  label: string
  value: number
}

interface BarListProps {
  rows: BarListRow[]
  unit: [singular: string, plural: string]
  /** Shares the height of a filled panel equally between the rows. */
  fill?: boolean
}

/** Horizontal bars; every value is written next to its bar. */
export function BarList({ rows, unit, fill = false }: BarListProps) {
  const maximum = Math.max(1, ...rows.map(({ value }) => value))
  return (
    <ul className={fill ? 'flex flex-1 flex-col divide-y divide-line' : 'space-y-4'}>
      {rows.map(({ key, label, value }) => (
        <li key={key} className={fill ? 'flex flex-1 flex-col justify-center py-3' : undefined}>
          <p className="flex justify-between gap-4 text-sm">
            <span className="min-w-0 break-words">{label}</span>
            <span className="shrink-0 tabular-nums">
              {value} <span className="text-espresso-soft">{value === 1 ? unit[0] : unit[1]}</span>
            </span>
          </p>
          <div aria-hidden="true" className="mt-1.5 h-2 bg-ivory-deep/50">
            <div className="h-full rounded-r bg-burgundy" style={{ width: `${(value / maximum) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  )
}
