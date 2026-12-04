import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { cartOf, CUSTOMER, fakeApi, line, OFFLINE, open, PRODUCT, Reply, USER, VISITOR, type Call } from './store'

const GUEST_BAG = 'mn_guest_cart'

function saveGuestBag(quantity = 2) {
  localStorage.setItem(GUEST_BAG, JSON.stringify({ merge_id: 'merge-1', items: [{ product_id: 7, quantity }] }))
}

/** Prices a guest bag like the server. */
function quote({ body }: Call) {
  const items = body.items.map(({ quantity }: { quantity: number }) => line(quantity, { id: null }))
  return { ...cartOf(...items), unavailable_product_ids: [] }
}

const merged = { ...cartOf(line(2)), merge: { already_merged: false, adjustments: [] } }

describe('guest bag', () => {
  it('survives a reload and stores no prices', async () => {
    saveGuestBag()
    fakeApi({ ...VISITOR, 'POST /cart/quote/': quote })
    await open('/cart')

    expect(await screen.findByRole('link', { name: 'Shopping bag, 2 items' })).toBeInTheDocument()
    expect((await screen.findByText('Subtotal')).nextSibling).toHaveTextContent('600')
    expect(localStorage.getItem(GUEST_BAG)).not.toMatch(/price|300/)
  })

  it('changes a quantity and removes a product', async () => {
    saveGuestBag()
    const api = fakeApi({ ...VISITOR, 'POST /cart/quote/': quote })
    const user = await open('/cart')

    await user.selectOptions(await screen.findByLabelText('Quantity of After Hours'), '3')
    expect(await screen.findByRole('link', { name: 'Shopping bag, 3 items' })).toBeInTheDocument()
    expect(api.to('POST', '/cart/quote/').at(-1)?.body).toEqual({ items: [{ product_id: 7, quantity: 3 }] })

    await user.click(screen.getByRole('button', { name: /Remove.*After Hours/ }))
    expect(await screen.findByText(/your bag is empty/i)).toBeInTheDocument()
    expect(JSON.parse(localStorage.getItem(GUEST_BAG) ?? '{"items":[]}').items).toEqual([])
  })

  it('keeps the old quantity when the stock is not enough', async () => {
    saveGuestBag(2)
    fakeApi({
      ...VISITOR,
      'POST /cart/quote/': ({ body }: Call) => ({
        ...cartOf(line(body.items[0].quantity, { id: null, available: body.items[0].quantity > 2 ? 2 : 5 })),
        unavailable_product_ids: [],
      }),
    })
    const user = await open('/cart')
    await user.selectOptions(await screen.findByLabelText('Quantity of After Hours'), '4')

    expect(await screen.findByRole('alert')).toHaveTextContent('Only 2 of After Hours available.')
    expect(JSON.parse(localStorage.getItem(GUEST_BAG)!).items).toEqual([{ product_id: 7, quantity: 2 }])
  })

  it('ignores a tampered bag', async () => {
    localStorage.setItem(GUEST_BAG, JSON.stringify({ merge_id: 'm', items: [{ product_id: 'x', quantity: -4 }] }))
    const api = fakeApi(VISITOR)
    await open('/cart')
    expect(await screen.findByText(/your bag is empty/i)).toBeInTheDocument()
    expect(api.to('POST', '/cart/quote/')).toEqual([])
  })

  it('offers another try when the server cannot be reached', async () => {
    saveGuestBag()
    const api = fakeApi({ ...VISITOR, 'POST /cart/quote/': OFFLINE })
    const user = await open('/cart')
    const retry = await screen.findByRole('button', { name: /try again/i })
    api.answers['POST /cart/quote/'] = quote
    await user.click(retry)
    expect(await screen.findByLabelText('Quantity of After Hours')).toBeInTheDocument()
  })
})

describe('merging the bag when signing in', () => {
  async function signIn() {
    const user = await open('/login')
    await user.type(await screen.findByLabelText('Email'), USER.email)
    await user.type(screen.getByLabelText('Password'), 'Parfum-de-nuit-26')
    await user.click(within(screen.getByRole('main')).getByRole('button', { name: 'Sign in' }))
    return user
  }
  const session = { ...CUSTOMER, 'POST /auth/refresh/': new Reply(401), 'POST /auth/login/': { access: 'token-1', user: USER } }

  it('sends the guest bag once and empties it', async () => {
    saveGuestBag()
    const api = fakeApi({ ...session, 'POST /cart/quote/': quote, 'POST /cart/merge/': merged })
    await signIn()

    await waitFor(() => expect(api.to('POST', '/cart/merge/')).toHaveLength(1))
    expect(api.to('POST', '/cart/merge/')).toMatchObject([
      { body: { merge_id: 'merge-1', items: [{ product_id: 7, quantity: 2 }] }, token: 'Bearer token-1' },
    ])
    expect(await screen.findByRole('link', { name: 'Shopping bag, 2 items' })).toBeInTheDocument()
    await waitFor(() => expect(localStorage.getItem(GUEST_BAG)).toBeNull())
  })

  it('keeps the guest bag, with the same id, when the merge fails', async () => {
    saveGuestBag()
    const api = fakeApi({ ...session, 'POST /cart/quote/': quote, 'POST /cart/merge/': new Reply(500) })
    await signIn()
    await waitFor(() => expect(api.to('POST', '/cart/merge/').length).toBeGreaterThan(0))
    expect(JSON.parse(localStorage.getItem(GUEST_BAG)!).merge_id).toBe('merge-1')
  })

  it('tells the customer what did not fit', async () => {
    saveGuestBag()
    const adjustments = [
      { product_id: 7, name: 'After Hours', code: 'insufficient_stock', requested: 2, added: 1, available: 1 },
    ]
    fakeApi({ ...CUSTOMER, 'POST /cart/merge/': { ...merged, merge: { already_merged: false, adjustments } } })
    await open('/cart')
    expect(await screen.findByText(/After Hours: 1 of 2 added/)).toBeInTheDocument()
  })

  it('shows a wrong password and stays on the page', async () => {
    fakeApi({ ...session, 'POST /auth/login/': new Reply(401, { detail: 'Wrong email or password.' }) })
    await signIn()
    expect(await screen.findByText('Wrong email or password.')).toBeInTheDocument()
    expect(window.location.pathname).toBe('/login')
  })
})

describe('customer bag', () => {
  it('cannot be checked out with a sold out product', async () => {
    fakeApi({ ...CUSTOMER, 'GET /cart/': cartOf(line(2, { available: 0, status: 'insufficient_stock' })) })
    await open('/cart')
    expect(await screen.findByText(/out of stock/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Proceed to checkout' })).toBeDisabled()
  })

  it('is not left in the browser after signing out', async () => {
    fakeApi({ ...CUSTOMER, 'GET /cart/': cartOf(line(2)), 'POST /auth/logout/': new Reply(204) })
    const user = await open('/account')
    await screen.findByRole('link', { name: 'Shopping bag, 2 items' })
    await user.click((await screen.findAllByRole('button', { name: /sign out/i }))[0])
    expect(await screen.findByRole('link', { name: 'Shopping bag, 0 items' })).toBeInTheDocument()
    expect(localStorage.getItem(GUEST_BAG)).toBeNull()
  })

  it('adds a product from its page', async () => {
    const api = fakeApi({
      ...CUSTOMER,
      [`GET /products/${PRODUCT.slug}/`]: PRODUCT,
      'POST /cart/items/': cartOf(line(2)),
    })
    const user = await open(`/products/${PRODUCT.slug}`)
    await user.selectOptions(await screen.findByLabelText('Quantity'), '2')
    await user.click(screen.getByRole('button', { name: 'Add to bag' }))
    expect(await screen.findByRole('link', { name: 'Shopping bag, 2 items' })).toBeInTheDocument()
    expect(api.to('POST', '/cart/items/')[0].body).toEqual({ product_id: 7, quantity: 2 })
  })
})
