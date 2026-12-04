import { useState } from 'react'
import { STAR } from './star'

const RATINGS = [
  { value: 1, label: 'Poor' },
  { value: 2, label: 'Fair' },
  { value: 3, label: 'Good' },
  { value: 4, label: 'Very good' },
  { value: 5, label: 'Excellent' },
]

interface RatingInputProps {
  /** 0 while nothing is chosen. */
  value: number
  onChange: (value: number) => void
  error?: string
}

/** Five stars that work as radio buttons, also with the arrow keys. */
export function RatingInput({ value, onChange, error }: RatingInputProps) {
  const [hovered, setHovered] = useState(0)
  const shown = hovered || value

  return (
    <fieldset aria-describedby={error ? 'rating-error' : undefined}>
      <legend className="eyebrow">Your rating</legend>
      <div className="mt-1 flex flex-wrap items-center gap-x-3">
        <div className="-ml-2 flex" onPointerLeave={() => setHovered(0)}>
          {RATINGS.map((rating) => (
            <label
              key={rating.value}
              onPointerEnter={(event) => event.pointerType === 'mouse' && setHovered(rating.value)}
              className={`relative cursor-pointer p-2 has-focus-visible:outline-2 has-focus-visible:outline-burgundy ${
                rating.value <= shown ? 'text-burgundy' : 'text-taupe'
              }`}
            >
              <input
                type="radio"
                name="rating"
                value={rating.value}
                checked={rating.value === value}
                onChange={() => onChange(rating.value)}
                className="sr-only"
              />
              <svg aria-hidden="true" viewBox="0 0 24 24" className="size-7" fill="currentColor">
                <path d={STAR} />
              </svg>
              <span className="sr-only">
                {rating.value} {rating.value === 1 ? 'star' : 'stars'}, {rating.label}
              </span>
            </label>
          ))}
        </div>
        <span aria-hidden="true" className="text-sm text-espresso-soft">
          {RATINGS.find((rating) => rating.value === shown)?.label}
        </span>
      </div>
      {error && (
        <p id="rating-error" role="alert" className="mt-1.5 text-xs text-burgundy">
          {error}
        </p>
      )}
    </fieldset>
  )
}
