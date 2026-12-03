export interface AdminSection {
  to: string
  label: string
  description: string
}

/** Sections of the administration, in menu order. */
export const ADMIN_SECTIONS: AdminSection[] = [
  { to: '/admin/orders', label: 'Orders', description: 'Find orders, ship them, or cancel and refund them.' },
]
