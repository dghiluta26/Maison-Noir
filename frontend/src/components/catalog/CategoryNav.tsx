import { Link, type To } from 'react-router'
import type { CategoryListItem } from '../../types/catalog'

interface CategoryNavProps {
  categories: CategoryListItem[]
  /** Slug of the open category; empty for all products. */
  current: string
  /** Link of a category (keeps the other filters in the URL). */
  categoryLink: (slug: string) => To
}

/** Links to the page of each category, and to the collections. */
export function CategoryNav({ categories, current, categoryLink }: CategoryNavProps) {
  const links = [
    { slug: '', name: 'All' },
    ...categories,
  ]
  return (
    <nav aria-label="Categories and collections" className="mt-8">
      <ul className="flex flex-wrap gap-x-7 gap-y-2">
        {links.map(({ slug, name }) => (
          <li key={slug}>
            <Link
              to={categoryLink(slug)}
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
        {/* Another page, not a filter of this one. */}
        <li className="xl:border-l xl:border-taupe xl:pl-7">
          <Link
            to="/collections"
            className="inline-block border-b border-transparent py-1.5 text-xs font-semibold tracking-[0.14em] text-espresso-soft uppercase transition-colors hover:text-burgundy"
          >
            Collections
          </Link>
        </li>
      </ul>
    </nav>
  )
}
