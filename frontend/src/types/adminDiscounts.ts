/** Discount codes in the administration. They mirror the admin API (role "admin" only). */
export type DiscountType = 'percentage' | 'fixed'

export interface AdminDiscount {
  id: number
  code: string
  type: DiscountType
  /** Percentage, or amount in lei. */
  value: string
  expires_at: string
  max_uses: number
  is_active: boolean
  /** Paid orders. */
  used_count: number
  /** Unpaid orders that still hold a use. */
  held_count: number
  remaining_uses: number
  state: 'active' | 'inactive' | 'expired' | 'used_up'
  created_at: string
  updated_at: string
}

export interface DiscountPayload {
  code: string
  type: DiscountType
  value: string
  /** Without an offset: the server reads it in its own time zone. */
  expires_at: string
  max_uses: number
  is_active: boolean
}

/** Query parameters of GET /api/admin/discount-codes/. Empty values are not sent. */
export interface AdminDiscountQuery {
  search?: string
  /** "true", "false" or "". */
  is_active?: string
  /** 1-based page number. */
  page?: number
}
