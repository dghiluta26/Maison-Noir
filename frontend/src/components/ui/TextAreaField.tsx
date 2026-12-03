import type { TextareaHTMLAttributes } from 'react'

interface TextAreaFieldProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string
  name: string
  error?: string
}

/** Labelled multi-line input with an accessible error message. */
export function TextAreaField({ label, name, error, id = name, className, rows = 4, ...textarea }: TextAreaFieldProps) {
  const errorId = error ? `${id}-error` : undefined
  return (
    <div className={className}>
      <label htmlFor={id} className="eyebrow">
        {label}
      </label>
      <textarea
        id={id}
        name={name}
        rows={rows}
        aria-invalid={error ? true : undefined}
        aria-describedby={errorId}
        className={`mt-2 block w-full border bg-ivory px-4 py-3 text-sm text-espresso transition-colors focus:border-espresso ${
          error ? 'border-burgundy' : 'border-line'
        }`}
        {...textarea}
      />
      {error && (
        <p id={errorId} className="mt-1.5 text-xs text-burgundy">
          {error}
        </p>
      )}
    </div>
  )
}
