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

const dayLabel = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })

/** "2026-11-30" as "30 Nov". */
export function formatDay(day: string): string {
  return dayLabel.format(new Date(`${day}T00:00:00Z`))
}

/** The first round number (1, 2 or 5 times a power of ten) that is not below `value`. */
export function roundMaximum(value: number): number {
  if (value <= 0) return 1
  const power = 10 ** Math.floor(Math.log10(value))
  return ([1, 2, 5].find((step) => step * power >= value) ?? 10) * power
}
