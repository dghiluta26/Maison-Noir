export interface AdminSection {
  to: string
  label: string
  description: string
}

/** Sections of the administration, in menu order. */
export const ADMIN_SECTIONS: AdminSection[] = [
  { to: '/admin/orders', label: 'Orders', description: 'Find orders, ship them, or cancel and refund them.' },
  { to: '/admin/products', label: 'Products', description: 'Add and edit products, their stock and images.' },
  { to: '/admin/categories', label: 'Categories', description: 'Organise the product types of the store.' },
  { to: '/admin/collections', label: 'Collections', description: 'Edit the collections, their stories and images.' },
  { to: '/admin/customers', label: 'Customers', description: 'See the customer accounts and find their orders.' },
  { to: '/admin/discounts', label: 'Discount codes', description: 'Add discount codes, limit their uses or deactivate them.' },
  { to: '/admin/reviews', label: 'Reviews', description: 'Read the product reviews, hide them or show them again.' },
]
