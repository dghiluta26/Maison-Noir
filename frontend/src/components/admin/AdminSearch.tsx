import type { FormEvent } from 'react'

interface AdminSearchProps {
  label: string
  placeholder: string
  value: string
  onSearch: (term: string) => void
}

/** Search box of an admin list. */
export function AdminSearch({ label, placeholder, value, onSearch }: AdminSearchProps) {
  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const term = new FormData(event.currentTarget).get('search')
    onSearch(typeof term === 'string' ? term.trim() : '')
  }

  return (
    <form role="search" onSubmit={handleSubmit} className="flex w-full max-w-md">
      <label htmlFor="admin-search" className="sr-only">
        {label}
      </label>
      <input
        // Re-created when the URL changes, so Back / Forward update the box.
        key={value}
        id="admin-search"
        name="search"
        type="search"
        defaultValue={value}
        placeholder={placeholder}
        autoComplete="off"
        className="min-w-0 flex-1 border border-r-0 border-line bg-ivory px-4 py-3 text-sm text-espresso placeholder:text-espresso-soft focus:border-espresso"
      />
      <button type="submit" className="btn-primary px-5">
        Search
      </button>
    </form>
  )
}
