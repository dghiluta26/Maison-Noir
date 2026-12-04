import { screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { cartOf, CUSTOMER, fakeApi, line, OFFLINE, open, PRODUCT, Reply, USER, VISITOR, type Call } from './store'

describe('protected pages', () => {
  it.each(['/checkout', '/account', '/account/orders', '/admin'])('%s sends visitors to the sign in page', async (path) => {
    fakeApi(VISITOR)
    await open(path)
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(window.location.pathname).toBe('/login')
  })

  it('signing in returns to the page that was asked for', async () => {
    fakeApi({
      ...CUSTOMER,
      'POST /auth/refresh/': new Reply(401),
      'POST /auth/login/': { access: 'token-1', user: USER },
    })
    const user = await open('/checkout')
    await user.type(await screen.findByLabelText('Email'), USER.email)
    await user.type(screen.getByLabelText('Password'), 'Parfum-de-nuit-26{Enter}')
    expect(await screen.findByRole('heading', { name: 'Checkout' })).toBeInTheDocument()
  })

  it('a customer cannot open the administration', async () => {
    const api = fakeApi(CUSTOMER)
    await open('/admin')
    expect(await screen.findByText('Access denied')).toBeInTheDocument()
    expect(api.calls.filter((call) => call.path.startsWith('/admin'))).toEqual([])
  })

  it('an unknown address shows the not found page', async () => {
    fakeApi(VISITOR)
    await open('/nothing-here')
    expect(await screen.findByText('Page not found')).toBeInTheDocument()
  })
})

describe('session', () => {
  it('an expired access token is renewed and the request repeated', async () => {
    let renewals = 0
    const api = fakeApi({
      ...CUSTOMER,
      'POST /auth/refresh/': () => ({ access: `token-${++renewals}`, user: USER }),
      'GET /cart/': ({ token }: Call) => (token === 'Bearer token-1' ? new Reply(401) : cartOf(line(3))),
    })
    await open('/cart')
    expect(await screen.findByRole('link', { name: 'Shopping bag, 3 items' })).toBeInTheDocument()
    expect(api.to('GET', '/cart/').at(-1)?.token).toBe('Bearer token-2')
  })

  it('an expired session returns to the sign in page', async () => {
    let renewals = 0
    fakeApi({
      ...CUSTOMER,
      'POST /auth/refresh/': () => (renewals++ === 0 ? { access: 'token-1', user: USER } : new Reply(401)),
      'GET /cart/': cartOf(line()),
      'GET /addresses/': new Reply(401),
    })
    await open('/checkout')
    await waitFor(() => expect(window.location.pathname).toBe('/login'))
  })

  it('tokens are never saved in the browser storage', async () => {
    fakeApi(CUSTOMER)
    await open('/account')
    await screen.findByRole('link', { name: 'Shopping bag, 0 items' })
    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain('token-1')
  })
})

describe('register', () => {
  async function fill() {
    const user = await open('/register')
    await user.type(await screen.findByLabelText('First name'), 'Ana')
    await user.type(screen.getByLabelText('Last name'), 'Pop')
    await user.type(screen.getByLabelText('Email'), USER.email)
    await user.type(screen.getByLabelText('Password'), 'Parfum-de-nuit-26')
    await user.type(screen.getByLabelText('Confirm password'), 'Parfum-de-nuit-26')
    await user.click(screen.getByRole('button', { name: 'Create account' }))
  }

  it('shows the server error under its field', async () => {
    fakeApi({ ...VISITOR, 'POST /auth/register/': new Reply(400, { email: ['This email is already used.'] }) })
    await fill()
    expect(await screen.findByText('This email is already used.')).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true')
  })

  it('opens a session', async () => {
    const api = fakeApi({ ...CUSTOMER, 'POST /auth/refresh/': new Reply(401), 'POST /auth/register/': { access: 't', user: USER } })
    await fill()
    await waitFor(() => expect(window.location.pathname).toBe('/'))
    expect(api.to('POST', '/auth/register/')).toHaveLength(1)
    expect(await screen.findByRole('link', { name: 'My account (Ana)' })).toBeInTheDocument()
  })
})

describe('favourites', () => {
  const page = { [`GET /products/${PRODUCT.slug}/`]: PRODUCT }

  it('ask visitors to sign in', async () => {
    fakeApi({ ...VISITOR, ...page })
    const user = await open(`/products/${PRODUCT.slug}`)
    await user.click(await screen.findByRole('button', { name: /add.* favourites/i }))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('are saved and removed', async () => {
    const api = fakeApi({
      ...CUSTOMER,
      ...page,
      'POST /wishlist/': new Reply(201, { id: 5, product: PRODUCT, created_at: '2026-12-01T10:00:00Z' }),
      'DELETE /wishlist/5/': new Reply(204),
    })
    const user = await open(`/products/${PRODUCT.slug}`)
    await user.click(await screen.findByRole('button', { name: /add.* favourites/i }))
    expect(await screen.findByRole('link', { name: 'Favourites, 1 product' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /remove.* favourites/i }))
    expect(await screen.findByRole('link', { name: 'Favourites, 0 products' })).toBeInTheDocument()
    expect(api.to('POST', '/wishlist/')[0].body).toEqual({ product_id: 7 })
    await waitFor(() => expect(api.to('DELETE', '/wishlist/5/')).toHaveLength(1))
  })

  it('go back when saving fails', async () => {
    fakeApi({ ...CUSTOMER, ...page, 'POST /wishlist/': OFFLINE })
    const user = await open(`/products/${PRODUCT.slug}`)
    await user.click(await screen.findByRole('button', { name: /add.* favourites/i }))
    expect(await screen.findByText('Not saved. Please try again.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /add.* favourites/i })).toBeInTheDocument()
  })
})
