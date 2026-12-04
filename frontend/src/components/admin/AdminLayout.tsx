import { Link, NavLink, Outlet, ScrollRestoration, useNavigate } from 'react-router'
import { useAuth } from '../../hooks/useAuth'
import { BackButton } from './BackButton'
import { ADMIN_SECTIONS } from './sections'

const menuLinkClass = ({ isActive }: { isActive: boolean }) =>
  [
    'block border-b-2 px-1 py-2 text-xs font-semibold tracking-[0.18em] whitespace-nowrap uppercase transition-colors lg:border-b-0 lg:border-l-2 lg:px-4 lg:py-3',
    isActive ? 'border-champagne text-ivory' : 'border-transparent text-taupe hover:text-champagne',
  ].join(' ')

/** Administration pages: a side menu on large screens, a scrollable menu on top on smaller ones. */
export function AdminLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  async function handleSignOut() {
    // Leave the protected page first, so it does not redirect to sign-in.
    navigate('/')
    await logout()
  }

  return (
    <div className="min-h-dvh lg:flex">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:bg-espresso focus:px-4 focus:py-2 focus:text-ivory"
      >
        Skip to content
      </a>

      <header className="bg-espresso text-ivory lg:sticky lg:top-0 lg:flex lg:h-dvh lg:w-64 lg:shrink-0 lg:flex-col lg:overflow-y-auto">
        <div className="flex items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:block lg:py-8">
          <Link
            to="/admin"
            className="font-serif text-lg tracking-[0.2em] whitespace-nowrap text-ivory"
            aria-label="MAISON NOIR — administration"
          >
            MAISON NOIR
          </Link>
          <p className="text-xs font-semibold tracking-[0.18em] text-champagne uppercase lg:mt-2">Administration</p>
        </div>

        <nav aria-label="Administration" className="overflow-x-auto px-4 sm:px-6 lg:px-2">
          <ul className="flex min-w-max gap-6 lg:block lg:min-w-0 lg:space-y-1">
            <li>
              <NavLink to="/admin" end className={menuLinkClass}>
                Dashboard
              </NavLink>
            </li>
            {ADMIN_SECTIONS.map(({ to, label }) => (
              <li key={to}>
                <NavLink to={to} className={menuLinkClass}>
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-champagne/20 px-4 py-3 text-xs text-taupe sm:px-6 lg:mt-auto lg:block lg:space-y-3 lg:py-6">
          <p className="max-w-full break-all">{user?.email}</p>
          <p>
            <Link to="/" className="hover:text-champagne">
              View store
            </Link>
          </p>
          <button type="button" onClick={() => void handleSignOut()} className="cursor-pointer hover:text-champagne">
            Sign out
          </button>
        </div>
      </header>

      <main id="main" className="min-w-0 flex-1 px-4 py-8 sm:px-6 lg:px-10 lg:py-12">
        <BackButton />
        <Outlet />
      </main>
      <ScrollRestoration />
    </div>
  )
}
