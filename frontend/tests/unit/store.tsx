/* oxlint-disable react/only-export-components */
/** Renders the real pages, providers and services. Only the network is replaced. */
import { act, render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'

export interface Call {
  method: string
  path: string
  // The tests know the shape of each body they read.
  // oxlint-disable-next-line typescript/no-explicit-any
  body: any
  token: string | null
}
type Answer = unknown | ((call: Call) => unknown)

export class Reply {
  readonly status: number
  readonly data: unknown
  constructor(status: number, data: unknown = {}) {
    this.status = status
    this.data = data
  }
}

export const OFFLINE = new Reply(0)

export const USER = {
  id: 1, email: 'ana@shop.example', first_name: 'Ana', last_name: 'Pop', phone_number: '', role: 'customer',
}
export const PRODUCT = {
  id: 7, sku: 'MN-AH-P', slug: 'after-hours', name: 'After Hours', price: '300.00', stock_quantity: 5, in_stock: true,
  is_active: true, is_limited_edition: false, primary_image: null, images: [], description: 'A perfume', size: '',
  category: { id: 1, name: 'Perfumes', slug: 'perfumes' }, collection: { id: 1, name: 'After Hours', slug: 'after-hours' },
  rating_average: null, review_count: 0, details: {},
}
export const ADDRESS = {
  id: 3, label: 'Home', full_name: 'Ana Pop', phone: '0712345678', street: 'Str. Unirii 10', street_line2: '',
  city: 'Craiova', county: 'Dolj', postal_code: '200585', country: 'RO', is_default: true, created_at: '', updated_at: '',
}
export const OFFICE = { ...ADDRESS, id: 4, label: 'Office', is_default: false }
export const STANDARD = {
  id: 1, code: 'standard', name: 'Standard delivery', cost: '25.00', estimated_days_min: 3, estimated_days_max: 5,
  free_shipping_threshold: '750.00',
}
export const EXPRESS = { ...STANDARD, id: 2, code: 'express', name: 'Express delivery', cost: '45.00', free_shipping_threshold: null }

export function line(quantity = 1, changes = {}) {
  return {
    id: 11, product: PRODUCT, quantity, unit_price: '300.00', line_total: `${300 * quantity}.00`, available: 5, status: 'ok',
    ...changes,
  }
}

export function cartOf(...items: ReturnType<typeof line>[]) {
  return {
    items,
    item_count: items.reduce((sum, item) => sum + item.quantity, 0),
    subtotal: `${items.reduce((sum, item) => sum + Number(item.line_total), 0)}.00`,
    currency: 'RON',
    can_checkout: items.length > 0 && items.every((item) => item.status === 'ok'),
  }
}

export function quoteOf(changes = {}) {
  return {
    items: [line()], item_count: 1, delivery_method: STANDARD, subtotal: '300.00', discount_code: '',
    discount_total: '0.00', delivery_cost: '25.00', total: '325.00', currency: 'RON', ...changes,
  }
}

/** Answers "METHOD /path" (without the query); an unknown request answers 404. */
export function fakeApi(answers: Record<string, Answer>) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
    const { pathname, search } = new URL(url)
    const call: Call = {
      method: init.method ?? 'GET',
      path: pathname,
      body: typeof init.body === 'string' ? JSON.parse(init.body) : Object.fromEntries(new URLSearchParams(search)),
      token: new Headers(init.headers).get('Authorization'),
    }
    calls.push(call)
    const answer = answers[`${call.method} ${pathname}`] ?? new Reply(404, { detail: 'Not found.' })
    const result = await (typeof answer === 'function' ? answer(call) : answer)
    const reply = result instanceof Reply ? result : new Reply(200, result)
    if (reply.status === 0) throw new TypeError('network')
    return new Response(reply.status === 204 ? null : JSON.stringify(reply.data), {
      status: reply.status,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  return {
    calls,
    answers,
    to: (method: string, path: string) => calls.filter((call) => call.method === method && call.path === path),
  }
}

export const VISITOR = {
  'POST /auth/refresh/': new Reply(401, { detail: 'No session.' }),
  'GET /categories/': [],
  'GET /collections/': [],
  'GET /products/': { count: 0, next: null, previous: null, results: [] },
}

export const CUSTOMER = {
  ...VISITOR,
  'POST /auth/refresh/': { access: 'token-1', user: USER },
  'GET /cart/': cartOf(),
  'GET /wishlist/': [],
  'GET /orders/': [],
  'GET /addresses/': [ADDRESS],
  'GET /delivery-methods/': [STANDARD, EXPRESS],
}

/** Opens the store at `path`. */
export async function open(path: string) {
  window.history.replaceState(null, '', path)
  const [{ RouterProvider }, { AuthProvider }, { CartProvider }, { FavouritesProvider }, { router }] = await Promise.all([
    import('react-router/dom'),
    import('../../src/context/AuthProvider'),
    import('../../src/context/CartProvider'),
    import('../../src/context/FavouritesProvider'),
    import('../../src/router'),
  ])
  await act(async () => {
    render(
      <AuthProvider>
        <CartProvider>
          <FavouritesProvider>
            <RouterProvider router={router} />
          </FavouritesProvider>
        </CartProvider>
      </AuthProvider>,
    )
  })
  return userEvent.setup()
}
