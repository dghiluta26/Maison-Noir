import { Link } from 'react-router'
import type { CategoryListItem } from '../../types/catalog'

interface CategoryNavProps {
  categories: CategoryListItem[]
  /** Slug of the open category; empty for all products; null when neither is open. */
  current: string | null
}

/** Links to the page of each category. */
export function CategoryNav({ categories, current }: CategoryNavProps) {
  const links = [
    { slug: '', name: 'All', to: '/products' },
    ...categories.map(({ slug, name }) => ({ slug, name, to: `/products?category=${encodeURIComponent(slug)}` })),
  ]
  return (
    <nav aria-label="Categories" className="mt-8">
      <ul className="flex flex-wrap gap-x-7 gap-y-2">
        {links.map(({ slug, name, to }) => (
          <li key={slug}>
            <Link
              to={to}
              aria-current={slug === current ? 'page' : undefined}
              className={`inline-block border-b py-1.5 text-xs font-semibold tracking-[0.14em] uppercase transition-colors ${
                slug === current
                  ? 'border-burgundy text-espresso'
                  : 'border-transparent text-espresso-soft hover:text-burgundy'
              }`}
            >
              {name}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  )
}
