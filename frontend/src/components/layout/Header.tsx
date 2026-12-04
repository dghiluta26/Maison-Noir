import { Link, NavLink, useLocation, useNavigate } from 'react-router'
import { useAuth } from '../../hooks/useAuth'
import { useCart } from '../../hooks/useCart'
import { useFavourites } from '../../hooks/useFavourites'
import { useScrolledPast } from '../../hooks/useScrolledPast'
import { HeartIcon } from '../ui/HeartIcon'

/** On the homepage the header appears after scrolling this many pixels. */
const HOME_REVEAL_OFFSET = 80

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  [
    'border-b py-1 text-xs font-semibold tracking-[0.18em] whitespace-nowrap uppercase transition-colors',
    isActive
      ? 'border-champagne text-ivory'
      : 'border-transparent text-taupe hover:text-champagne',
  ].join(' ')

export function Header() {
  const isHome = useLocation().pathname === '/'
  const scrolled = useScrolledPast(HOME_REVEAL_OFFSET)

  // Homepage: the header floats over the full-screen hero and is hidden until the
  // visitor scrolls. It also appears when it receives keyboard focus (focus-within).
  // Other pages: a normal sticky header, always visible.
  const position = isHome
    ? [
        'fixed inset-x-0 top-0 transition-[translate,opacity] duration-500',
        scrolled
          ? 'translate-y-0 opacity-100'
          : 'pointer-events-none -translate-y-full opacity-0 focus-within:pointer-events-auto focus-within:translate-y-0 focus-within:opacity-100',
      ].join(' ')
    : 'sticky top-0'

  return (
    <header className={`${position} z-40 border-b border-champagne/20 bg-espresso/95 backdrop-blur-sm`}>
      <div className="page-container flex h-16 items-center justify-between gap-4 sm:h-20">
        <Link
          to="/"
          className="font-serif text-lg tracking-[0.2em] whitespace-nowrap text-ivory sm:text-2xl sm:tracking-brand"
          aria-label="MAISON NOIR — home"
        >
          MAISON NOIR
        </Link>

        <nav aria-label="Main" className="flex items-center gap-4 sm:gap-8 md:gap-5 lg:gap-8">
          <NavLink to="/products" className={navLinkClass}>
            Shop
          </NavLink>
          {/* On smaller screens, the collections are linked from the shop and the footer. */}
          <NavLink to="/collections" className={(state) => `${navLinkClass(state)} hidden lg:inline-block`}>
            Collections
          </NavLink>
          <AccountNav />
          <FavouritesLink />
          <BagLink />
        </nav>
      </div>
    </header>
  )
}

/** Heart with the number of favourites. On phones, the favourites are on the account page and in the footer. */
function FavouritesLink() {
  const { items } = useFavourites()
  const { pathname, search } = useLocation()
  const isActive = pathname === '/account' && new URLSearchParams(search).get('tab') === 'favourites'

  return (
    <Link
      to="/account?tab=favourites"
      aria-label={items.length === 1 ? 'Favourites, 1 product' : `Favourites, ${items.length} products`}
      className={`${navLinkClass({ isActive })} hidden items-center gap-1.5 sm:inline-flex`}
    >
      <HeartIcon filled={items.length > 0} className="size-4" />
      {items.length > 0 && (
        <span aria-hidden="true" className="text-champagne">
          {items.length}
        </span>
      )}
    </Link>
  )
}

/** Shopping bag icon with the number of units in the bag. */
function BagLink() {
  const { itemCount } = useCart()
  const label = itemCount === 1 ? 'Shopping bag, 1 item' : `Shopping bag, ${itemCount} items`

  return (
    // Same style, height and underline as the other header links; the count sits inline.
    <NavLink to="/cart" aria-label={label} className={(state) => `${navLinkClass(state)} inline-flex items-center gap-1.5`}>
      <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.6">
        <path d="M5 8h14l-1.2 12.2a1 1 0 0 1-1 .8H7.2a1 1 0 0 1-1-.8L5 8Z" strokeLinejoin="round" />
        <path d="M9 10V6.5a3 3 0 0 1 6 0V10" strokeLinecap="round" />
      </svg>
      <span aria-hidden="true" className="hidden sm:inline">
        Bag
      </span>
      <span aria-hidden="true" className="text-champagne">
        {itemCount > 99 ? '99+' : itemCount}
      </span>
    </NavLink>
  )
}

/** Sign-in link for visitors; account link and sign-out for logged-in users. */
function AccountNav() {
  const { status, user, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()

  async function handleSignOut() {
    // Leave the current page first, so a protected page does not redirect to sign-in.
    navigate('/')
    await logout()
  }

  if (status === 'loading') {
    // Reserve the space while the session is being restored, to avoid a flicker.
    return <span aria-hidden="true" className="inline-block w-4 sm:w-16" />
  }

  if (status === 'authenticated' && user) {
    return (
      <>
        <NavLink to="/account" className={navLinkClass} aria-label={`My account (${user.first_name})`}>
          {/* Small screens: an icon, so the header fits a 360 px screen. */}
          <PersonIcon className="md:hidden" />
          <span className="hidden md:inline lg:hidden">Account</span>
          <span className="hidden lg:inline">{user.first_name}</span>
        </NavLink>
        {/* On small screens, the administration link is on the account page. */}
        {user.role === 'admin' && (
          <NavLink to="/admin" className={(state) => `${navLinkClass(state)} hidden md:inline-block`}>
            Admin
          </NavLink>
        )}
        {/* On small screens, sign out is on the account page. */}
        <button
          type="button"
          onClick={() => void handleSignOut()}
          className={`${navLinkClass({ isActive: false })} hidden md:inline-block`}
        >
          Sign out
        </button>
      </>
    )
  }

  return (
    // Remember the current page so the visitor returns to it after signing in.
    <NavLink
      to="/login"
      state={{ from: `${location.pathname}${location.search}` }}
      aria-label="Sign in"
      className={navLinkClass}
    >
      <PersonIcon className="sm:hidden" />
      <span className="hidden sm:inline">Sign in</span>
    </NavLink>
  )
}

function PersonIcon({ className }: { className: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className={`h-4 w-4 ${className}`} fill="none" stroke="currentColor" strokeWidth="1.6">
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7" strokeLinecap="round" />
    </svg>
  )
}
