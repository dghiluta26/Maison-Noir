import { Link, type To } from 'react-router'
import type { CategoryListItem } from '../../types/catalog'

interface CategoryNavProps {
  categories: CategoryListItem[]
  /** Slug of the open category; empty for all products. */
  current: string
  /** Link of a category (keeps the other filters in the URL). */
  categoryLink: (slug: string) => To
}

/** Links to the page of each category. */
export function CategoryNav({ categories, current, categoryLink }: CategoryNavProps) {
  const links = [
    { slug: '', name: 'All' },
    ...categories,
  ]
  return (
    <nav aria-label="Categories" className="mt-8">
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
      </ul>
    </nav>
  )
}
