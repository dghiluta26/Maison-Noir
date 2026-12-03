import { Link, Outlet } from 'react-router'
import { useAuth } from '../../hooks/useAuth'
import { StatusMessage } from '../ui/StatusMessage'

/**
 * Layout route for the administration pages; used inside <RequireAuth>. It only hides
 * the pages: the server refuses every admin request of other users (403).
 */
export function RequireAdmin() {
  const { user } = useAuth()

  if (user?.role !== 'admin') {
    return (
      <main className="page-container">
        <title>Access denied — MAISON NOIR</title>
        <StatusMessage
          role="alert"
          title="Access denied"
          action={
            <Link to="/" className="btn-primary">
              Return home
            </Link>
          }
        >
          This page is only for administrators.
        </StatusMessage>
      </main>
    )
  }

  return <Outlet />
}
