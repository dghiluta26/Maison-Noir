import type { Period } from '../types/adminStatistics'

/** The same time zone as the server, so that "today" is the same day. */
const STORE_TIME_ZONE = 'Europe/Bucharest'
// en-CA writes dates as YYYY-MM-DD.
const isoDay = new Intl.DateTimeFormat('en-CA', { timeZone: STORE_TIME_ZONE })

/** The last `days` days, today included. */
export function lastDays(days: number, now = new Date()): Period {
  const to = isoDay.format(now)
  const start = new Date(`${to}T00:00:00Z`)
  start.setUTCDate(start.getUTCDate() - days + 1)
  return { from: start.toISOString().slice(0, 10), to }
}

/** Same limit as the API. */
const MAX_PERIOD_DAYS = 366
const EARLIEST_DAY = '2000-01-01'

/** Message for a period that cannot be shown, or null. Days are compared as text, because of their format. */
export function periodError({ from, to }: Period, today: string): string | null {
  if (!from || !to) return 'Choose both dates.'
  if (from > to) return 'The end date is before the start date.'
  if (to > today) return 'The end date is in the future.'
  if (from < EARLIEST_DAY) return 'Choose a start date after 1999.'
  const days = (Date.parse(to) - Date.parse(from)) / 86_400_000 + 1
  return days > MAX_PERIOD_DAYS ? `Choose at most ${MAX_PERIOD_DAYS} days.` : null
}

const dayLabel = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const dayYearLabel = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
})

/** "2026-11-30" as "30 Nov 2026", or "30 Nov" without the year. */
export function formatDay(day: string, withYear = true): string {
  return (withYear ? dayYearLabel : dayLabel).format(new Date(`${day}T00:00:00Z`))
}

/** The first round number (1, 2 or 5 times a power of ten) that is not below `value`. */
export function roundMaximum(value: number): number {
  if (value <= 0) return 1
  const power = 10 ** Math.floor(Math.log10(value))
  return ([1, 2, 5].find((step) => step * power >= value) ?? 10) * power
}
