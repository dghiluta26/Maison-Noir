/** "1 review", "12 reviews". */
export function formatReviewCount(count: number): string {
  return count === 1 ? '1 review' : `${count} reviews`
}
