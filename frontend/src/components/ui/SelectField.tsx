import type { SelectHTMLAttributes } from 'react'

interface SelectFieldProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string
  name: string
  error?: string
}

/** Labelled select with an accessible error message. */
export function SelectField({ label, name, error, id = name, className, children, ...select }: SelectFieldProps) {
  const errorId = error ? `${id}-error` : undefined
  return (
    <div className={className}>
      <label htmlFor={id} className="eyebrow">
        {label}
      </label>
      <select
        id={id}
        name={name}
        aria-invalid={error ? true : undefined}
        aria-describedby={errorId}
        className={`mt-2 block w-full border bg-ivory px-4 py-3 text-sm text-espresso transition-colors focus:border-espresso ${
          error ? 'border-burgundy' : 'border-line'
        }`}
        {...select}
      >
        {children}
      </select>
      {error && (
        <p id={errorId} className="mt-1.5 text-xs text-burgundy">
          {error}
        </p>
      )}
    </div>
  )
}
