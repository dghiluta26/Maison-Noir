/** Public review (GET /api/products/{slug}/reviews/). */
export interface Review {
  id: number
  /** For example "Ana P.". */
  author: string
  /** 1 to 5. */
  rating: number
  /** "" when the customer left only a rating. */
  comment: string
  created_at: string
}
