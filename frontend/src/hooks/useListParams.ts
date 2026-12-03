import { useSearchParams } from 'react-router'

/** Filters and page of an admin list, kept in the URL so links, Back and reload work. */
export function useListParams() {
  const [params, setParams] = useSearchParams()
  const requested = params.get('page') ?? ''
  const page = /^[1-9]\d*$/.test(requested) ? Number(requested) : 1

  /** The URL query with some values changed; changing a filter goes back to the first page. */
  function withValues(values: Record<string, string>): string {
    const next = new URLSearchParams(params)
    next.delete('page')
    for (const [name, value] of Object.entries(values)) {
      if (value) next.set(name, value)
      else next.delete(name)
    }
    return next.toString()
  }

  return {
    page,
    get: (name: string) => (params.get(name) ?? '').trim(),
    linkTo: (values: Record<string, string>) => ({ search: withValues(values) }),
    update: (values: Record<string, string>) => setParams(withValues(values)),
    pageLink: (target: number) => ({ search: withValues({ page: target > 1 ? String(target) : '' }) }),
  }
}
