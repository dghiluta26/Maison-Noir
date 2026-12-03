import { useId, type ReactNode } from 'react'

/** Titled box on a detail page. */
export function Panel({ title, children }: { title: string; children: ReactNode }) {
  const headingId = useId()
  return (
    <section aria-labelledby={headingId} className="border border-line bg-ivory p-5 sm:p-8">
      <h2 id={headingId} className="mb-4 text-2xl">
        {title}
      </h2>
      {children}
    </section>
  )
}
