import { useId, type FormEvent } from 'react'

/** Same limit as the server. */
const MAX_CODE_LENGTH = 50

interface DiscountFieldProps {
  /** Text in the field, not used until it is applied. */
  draft: string
  onDraftChange: (draft: string) => void
  /** Code accepted or being checked by the server, or "". */
  applied: string
  error: string | null
  /** The totals are being calculated. */
  busy: boolean
  disabled: boolean
  onApply: () => void
  onRemove: () => void
}

/** Discount code of the checkout; the server checks it and calculates the discount. */
export function DiscountField(props: DiscountFieldProps) {
  const { draft, onDraftChange, applied, error, busy, disabled, onApply, onRemove } = props
  const id = useId()

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (draft.trim() && !busy) onApply()
  }

  return (
    <div className="mt-6 border-y border-line py-6">
      {applied ? (
        <div className="flex items-start justify-between gap-4 text-sm">
          <p role="status" className="min-w-0 break-words">
            {busy ? 'Checking the code: ' : 'Discount code: '}
            <span className="font-semibold">{applied}</span>
          </p>
          <button
            type="button"
            disabled={disabled}
            onClick={onRemove}
            className="eyebrow shrink-0 border-b border-transparent py-1 hover:border-burgundy hover:text-burgundy disabled:opacity-50"
          >
            Remove<span className="sr-only"> the discount code</span>
          </button>
        </div>
      ) : (
        <form noValidate onSubmit={handleSubmit}>
          <label htmlFor={id} className="eyebrow">
            Discount code
          </label>
          <div className="mt-2 flex">
            <input
              id={id}
              value={draft}
              maxLength={MAX_CODE_LENGTH}
              autoComplete="off"
              autoCapitalize="characters"
              spellCheck={false}
              // Back to the field when the code was refused.
              autoFocus={error !== null}
              disabled={disabled}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? `${id}-error` : undefined}
              onChange={(event) => onDraftChange(event.target.value)}
              className={`min-w-0 flex-1 border border-r-0 bg-ivory px-4 py-3 text-sm uppercase focus:border-espresso ${
                error ? 'border-burgundy' : 'border-line'
              }`}
            />
            <button type="submit" disabled={disabled} className="btn-outline px-5">
              Apply
            </button>
          </div>
          {error && (
            <p id={`${id}-error`} role="alert" className="mt-2 text-xs text-burgundy">
              {error}
            </p>
          )}
        </form>
      )}
    </div>
  )
}
