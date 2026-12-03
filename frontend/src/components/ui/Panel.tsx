import { useId, type ReactNode } from 'react'

interface PanelProps {
  title: string
  /** Takes the full height of its place; the content can grow with `flex-1`. */
  fill?: boolean
  children: ReactNode
}

/** Titled box on a detail page. */
export function Panel({ title, fill = false, children }: PanelProps) {
  const headingId = useId()
  return (
    <section aria-labelledby={headingId} className={`border border-line bg-ivory p-5 sm:p-8 ${fill ? 'flex h-full flex-col' : ''}`}>
      <h2 id={headingId} className="mb-4 text-2xl">
        {title}
      </h2>
      {children}
    </section>
  )
}
