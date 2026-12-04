const STAR = 'M12 2.6l2.9 5.9 6.5.9-4.7 4.6 1.1 6.5L12 17.4l-5.8 3.1 1.1-6.5L2.6 9.4l6.5-.9z'
const POSITIONS = [0, 1, 2, 3, 4]

function Row() {
  return (
    <svg viewBox="0 0 120 24" className="h-full w-full" fill="currentColor">
      {POSITIONS.map((position) => (
        <path key={position} d={STAR} transform={`translate(${position * 24})`} />
      ))}
    </svg>
  )
}

/** Five stars filled up to the rating, e.g. 4.3. Read by screen readers as "4.3 out of 5 stars". */
export function Stars({ rating, className = 'h-4' }: { rating: number; className?: string }) {
  return (
    <span
      role="img"
      aria-label={`${rating} out of 5 stars`}
      className={`relative inline-block aspect-[5/1] shrink-0 ${className}`}
    >
      <span className="absolute inset-0 text-taupe/60">
        <Row />
      </span>
      <span className="absolute inset-0 text-burgundy" style={{ clipPath: `inset(0 ${100 - rating * 20}% 0 0)` }}>
        <Row />
      </span>
    </span>
  )
}
