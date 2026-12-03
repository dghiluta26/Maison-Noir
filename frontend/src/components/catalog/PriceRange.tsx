import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { formatPrice } from '../../utils/format'

interface PriceRangeProps {
  /** Ends of the slider, in lei. */
  min: number
  max: number
  step: number
  /** Chosen prices; undefined when that side has no limit. */
  from?: number
  to?: number
  /** Called when a point is released; undefined for the end of the slider. */
  onChange: (from: number | undefined, to: number | undefined) => void
}

/** Slider with two points: drag them (or use the arrow keys) to choose a price range. A point pushes the other one. */
export function PriceRange({ min, max, step, from, to, onChange }: PriceRangeProps) {
  const clamp = (value: number) => Math.min(Math.max(value, min), max)
  const chosenLow = clamp(from ?? min)
  const chosenHigh = clamp(to ?? max)
  const [[low, high], setRange] = useState([chosenLow, chosenHigh])

  // Back, Forward and "clear" change the chosen prices from outside.
  const [shown, setShown] = useState([chosenLow, chosenHigh])
  if (shown[0] !== chosenLow || shown[1] !== chosenHigh) {
    setShown([chosenLow, chosenHigh])
    setRange([chosenLow, chosenHigh])
  }

  // React's onChange runs while dragging; the native event runs once, on release.
  const slider = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const element = slider.current
    const handleRelease = () => onChange(low > min ? low : undefined, high < max ? high : undefined)
    element?.addEventListener('change', handleRelease)
    return () => element?.removeEventListener('change', handleRelease)
  }, [low, high, min, max, onChange])

  const percent = (value: number) => `${((value - min) / (max - min)) * 100}%`
  const limits = { type: 'range', min, max, step, className: 'range-point' } as const

  return (
    <div role="group" aria-labelledby="price-range-label">
      <div className="flex min-h-6 flex-wrap items-center justify-between gap-x-4">
        <span id="price-range-label" className="eyebrow">
          Price
        </span>
        <span className="text-sm">
          {formatPrice(low)} – {formatPrice(high)}
        </span>
      </div>
      <div
        ref={slider}
        className="relative mt-2 h-11"
        style={{ '--low': percent(low), '--high': percent(high) } as CSSProperties}
      >
        {/* The line ends under the centre of the points. */}
        <div aria-hidden="true" className="absolute inset-x-3 top-1/2 h-0.5 -translate-y-1/2 bg-taupe">
          <div className="absolute inset-y-0 right-[calc(100%-var(--high))] left-(--low) bg-burgundy" />
        </div>
        <input
          {...limits}
          aria-label="Minimum price"
          aria-valuetext={formatPrice(low)}
          value={low}
          onChange={(event) => setRange([event.target.valueAsNumber, Math.max(event.target.valueAsNumber, high)])}
          // When both points meet at the right end, this one must stay on top to be dragged back.
          style={{ zIndex: low > (min + max) / 2 ? 1 : undefined }}
        />
        <input
          {...limits}
          aria-label="Maximum price"
          aria-valuetext={formatPrice(high)}
          value={high}
          onChange={(event) => setRange([Math.min(event.target.valueAsNumber, low), event.target.valueAsNumber])}
        />
      </div>
    </div>
  )
}
