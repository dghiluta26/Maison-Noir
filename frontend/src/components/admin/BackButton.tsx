import { useLocation, useNavigate } from 'react-router'

/** Arrow to the previous page, so the filters of a list are kept. Hidden on the dashboard. */
export function BackButton() {
  const navigate = useNavigate()
  const path = useLocation().pathname.replace(/\/+$/, '')
  if (path === '/admin') return null

  function handleClick() {
    // React Router counts the pages visited in this tab.
    const visited = (window.history.state as { idx?: number } | null)?.idx ?? 0
    if (visited > 0) navigate(-1)
    // Opened from a link: one level up, e.g. from an order to all the orders.
    else navigate(path.slice(0, path.lastIndexOf('/')), { replace: true })
  }

  return (
    <button
      type="button"
      onClick={handleClick}
      className="mb-5 -ml-2 inline-flex min-h-11 cursor-pointer items-center gap-2 px-2 text-sm text-espresso-soft transition-colors hover:text-burgundy"
    >
      <svg aria-hidden="true" viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.6">
        <path d="M15 5l-7 7 7 7" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      Back
    </button>
  )
}
