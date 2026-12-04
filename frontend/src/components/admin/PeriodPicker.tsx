import { useState, type FormEvent } from 'react'
import type { Period } from '../../types/adminStatistics'
import { lastDays, periodError } from '../../utils/statistics'
import { FormField } from '../ui/FormField'

const PRESETS = [7, 30, 90]

interface PeriodPickerProps {
  period: Period
  onChange: (period: Period) => void
}

/** Buttons for the last days and a form for any other period. */
export function PeriodPicker({ period, onChange }: PeriodPickerProps) {
  const [draft, setDraft] = useState(period)
  const [error, setError] = useState<string | null>(null)
  const today = lastDays(1).to

  function choose(next: Period) {
    setDraft(next)
    setError(null)
    onChange(next)
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const problem = periodError(draft, today)
    if (problem) setError(problem)
    else choose(draft)
  }

  return (
    <div className="mt-6 flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
      <div role="group" aria-label="Period" className="flex border border-line bg-ivory">
        {PRESETS.map((days) => {
          const preset = lastDays(days)
          const active = preset.from === period.from && preset.to === period.to
          return (
            <button
              key={days}
              type="button"
              aria-pressed={active}
              onClick={() => choose(preset)}
              className={`cursor-pointer px-4 py-3 text-xs font-semibold ${
                active ? 'bg-espresso text-ivory' : 'hover:text-burgundy'
              }`}
            >
              {days} days
            </button>
          )
        })}
      </div>

      <form noValidate onSubmit={handleSubmit} aria-label="Choose a period">
        <div className="flex flex-wrap items-end gap-3">
          {(['from', 'to'] as const).map((name) => (
            <FormField
              key={name}
              label={name === 'from' ? 'From' : 'To'}
              name={name}
              type="date"
              max={today}
              value={draft[name]}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? 'period-error' : undefined}
              onChange={(event) => setDraft({ ...draft, [name]: event.target.value })}
            />
          ))}
          <button type="submit" className="btn-primary">
            Show
          </button>
        </div>
        <p id="period-error" role="alert" className="text-xs text-burgundy">
          {error && <span className="mt-2 block">{error}</span>}
        </p>
      </form>
    </div>
  )
}
