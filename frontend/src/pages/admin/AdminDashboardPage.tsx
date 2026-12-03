import { Link } from 'react-router'
import { SalesStatistics } from '../../components/admin/SalesStatistics'
import { ADMIN_SECTIONS } from '../../components/admin/sections'
import { useAuth } from '../../hooks/useAuth'

/** Start page of the administration. */
export function AdminDashboardPage() {
  const { user } = useAuth()
  return (
    <>
      <title>Administration — MAISON NOIR</title>
      <p className="eyebrow">Administration</p>
      <h1 className="mt-2 text-4xl sm:text-5xl">Bonjour, {user?.first_name}</h1>
      <p className="mt-4 max-w-2xl text-sm leading-relaxed text-espresso-soft">
        Manage the orders, the catalogue and the customers of MAISON NOIR.
      </p>

      <ul className="mt-10 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {ADMIN_SECTIONS.map(({ to, label, description }) => (
          <li key={to}>
            <Link to={to} className="block h-full border border-line bg-ivory p-6 transition-colors hover:border-burgundy">
              <span className="block font-serif text-2xl">{label}</span>
              <span className="mt-2 block text-sm text-espresso-soft">{description}</span>
            </Link>
          </li>
        ))}
      </ul>

      <SalesStatistics />
    </>
  )
}
