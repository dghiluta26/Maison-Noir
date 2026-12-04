import { Link } from 'react-router'
import { useAsync } from '../../hooks/useAsync'
import { useAuth } from '../../hooks/useAuth'
import { getCategories } from '../../services/catalogService'

const CURRENT_YEAR = new Date().getFullYear()

const VISITOR_LINKS = [
  { to: '/login', label: 'Sign in' },
  { to: '/register', label: 'Create an account' },
]
const ACCOUNT_LINKS = [
  { to: '/account', label: 'My account' },
  { to: '/account/orders', label: 'My orders' },
  { to: '/account?tab=favourites', label: 'My favourites' },
]

export function Footer() {
  const { status } = useAuth()
  const categories = useAsync(getCategories, [])
  const accountLinks = status === 'authenticated' ? ACCOUNT_LINKS : VISITOR_LINKS

  return (
    <footer className="bg-espresso text-ivory">
      <div className="page-container grid gap-10 py-14 sm:grid-cols-2 lg:grid-cols-4">
        <div className="lg:col-span-2">
          <p className="font-serif text-2xl tracking-brand">MAISON NOIR</p>
          <p className="mt-3 font-serif text-xl text-champagne italic">
            The Art of Living Beautifully
          </p>
          <p className="mt-3 max-w-sm text-sm leading-relaxed text-taupe">
            Parisian fragrance &amp; living — fine fragrances, scented candles, home fragrance and
            design objects.
          </p>
        </div>

        <nav aria-label="Shop">
          <p className="text-xs font-semibold tracking-[0.18em] text-champagne uppercase">Shop</p>
          <ul className="mt-4 space-y-2 text-sm text-taupe">
            <li>
              <Link to="/products" className="transition-colors hover:text-ivory">
                All products
              </Link>
            </li>
            <li>
              <Link to="/collections" className="transition-colors hover:text-ivory">
                Collections
              </Link>
            </li>
            {categories.status === 'success' &&
              categories.data.map(({ slug, name }) => (
                <li key={slug}>
                  <Link to={`/products?category=${encodeURIComponent(slug)}`} className="transition-colors hover:text-ivory">
                    {name}
                  </Link>
                </li>
              ))}
          </ul>
        </nav>

        <nav aria-label="Account">
          <p className="text-xs font-semibold tracking-[0.18em] text-champagne uppercase">Account</p>
          <ul className="mt-4 space-y-2 text-sm text-taupe">
            {accountLinks.map(({ to, label }) => (
              <li key={to}>
                <Link to={to} className="transition-colors hover:text-ivory">
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>

      <div className="border-t border-white/10">
        <p className="page-container py-5 text-xs text-taupe">
          © {CURRENT_YEAR} MAISON NOIR — academic e-commerce project. Not a real store.
        </p>
      </div>
    </footer>
  )
}
