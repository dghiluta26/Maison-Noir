import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { ADDRESS, cartOf, CUSTOMER, EXPRESS, fakeApi, line, OFFICE, OFFLINE, open, quoteOf, Reply, type Call } from './store'

const SESSION = { ...CUSTOMER, 'GET /cart/': cartOf(line()), 'GET /addresses/': [ADDRESS, OFFICE] }
const ORDER = {
  ...quoteOf(), number: 'MN-261204-ABCDEF', status: 'new', payment_status: 'unpaid', delivery_method_name: 'Standard delivery',
  items: [{
    id: 1, product_name: 'After Hours', sku: 'MN-AH-P', unit_price: '300.00', quantity: 1, line_total: '300.00',
    product_slug: 'after-hours', primary_image: null,
  }],
}

/** Totals as the server calculates them, with one valid code. */
function quote({ body }: Call) {
  if (body.discount_code && body.discount_code !== 'NOIR10') {
    return new Reply(400, { discount_code: ['This discount code has expired.'], code: 'discount_expired' })
  }
  if (body.discount_code) return quoteOf({ discount_code: 'NOIR10', discount_total: '30.00', total: '295.00' })
  if (body.delivery_method_id === 2) return quoteOf({ delivery_method: EXPRESS, delivery_cost: '45.00', total: '345.00' })
  return quoteOf()
}

const total = () => screen.getByText('Total').nextSibling

async function openCheckout(answers = {}) {
  const api = fakeApi({ ...SESSION, 'POST /orders/quote/': quote, 'POST /orders/': new Reply(201, ORDER), ...answers })
  const user = await open('/checkout')
  await screen.findByText('Total')
  return { api, user }
}

describe('checkout', () => {
  it('starts with the default address and shows the server totals', async () => {
    await openCheckout()
    expect(screen.getByRole('radio', { name: /Home/ })).toBeChecked()
    expect(total()).toHaveTextContent('325')
  })

  it('sends only the choices, never amounts', async () => {
    const { api, user } = await openCheckout()
    await user.click(screen.getByRole('radio', { name: /Office/ }))
    await user.click(screen.getByRole('radio', { name: /Express/ }))
    await waitFor(() => expect(total()).toHaveTextContent('345'))
    await user.click(screen.getByRole('button', { name: 'Continue to payment' }))

    expect((await screen.findAllByText(new RegExp(ORDER.number))).length).toBeGreaterThan(0)
    const { discount_code: code = '', ...choices } = api.to('POST', '/orders/')[0].body
    expect(choices).toEqual({ address_id: 4, delivery_method_id: 2 })
    expect(code).toBe('')
  })

  it('a customer without addresses adds one first', async () => {
    let saved = false
    const { api, user } = await openCheckout({
      'GET /addresses/': () => (saved ? [ADDRESS] : []),
      'POST /addresses/': () => {
        saved = true
        return new Reply(201, ADDRESS)
      },
    })
    expect(screen.getByRole('button', { name: 'Continue to payment' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Save and use this address' }))
    expect(api.to('POST', '/addresses/')).toEqual([])
    expect(screen.getByLabelText('Postal code')).toHaveAttribute('aria-invalid', 'true')

    for (const [label, value] of [
      ['Full name', 'Ana Pop'], ['Phone', '0712345678'], ['Street and number', 'Str. Unirii 10'],
      ['City', 'Craiova'], ['County', 'Dolj'], ['Postal code', '200585'],
    ]) {
      const field = screen.getByLabelText(label)
      await (field instanceof HTMLSelectElement ? user.selectOptions(field, value) : user.type(field, value))
    }
    await user.click(screen.getByRole('button', { name: 'Save and use this address' }))
    expect(await screen.findByRole('radio', { name: /Home/ })).toBeChecked()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Continue to payment' })).toBeEnabled())
  })

  it('reloads the bag when a product was sold meanwhile', async () => {
    const { api, user } = await openCheckout({
      'POST /orders/': new Reply(409, { code: 'cart_not_ready', detail: 'Some products are no longer available.' }),
    })
    const before = api.to('GET', '/cart/').length
    await user.click(screen.getByRole('button', { name: 'Continue to payment' }))
    expect(await screen.findByText('Some products are no longer available.')).toBeInTheDocument()
    await waitFor(() => expect(api.to('GET', '/cart/').length).toBeGreaterThan(before))
  })

  it('an empty bag has no checkout', async () => {
    fakeApi({ ...CUSTOMER, 'GET /cart/': cartOf() })
    await open('/checkout')
    expect(await screen.findByText(/your bag is empty/i)).toBeInTheDocument()
  })

  it('offers another try when the totals cannot be loaded', async () => {
    const api = fakeApi({ ...SESSION, 'POST /orders/quote/': OFFLINE })
    const user = await open('/checkout')
    const retry = await screen.findByRole('button', { name: /try again/i })
    expect(screen.getByRole('button', { name: 'Continue to payment' })).toBeDisabled()
    api.answers['POST /orders/quote/'] = quote
    await user.click(retry)
    expect(await screen.findByText('Total')).toBeInTheDocument()
  })

  it('without Stripe, explains that payments are not available', async () => {
    const { user } = await openCheckout()
    await user.click(screen.getByRole('button', { name: 'Continue to payment' }))
    expect(await screen.findByText(/payments are not available/i)).toBeInTheDocument()
  })
})

describe('discount code', () => {
  async function apply(user: Awaited<ReturnType<typeof open>>, code: string) {
    await user.type(await screen.findByLabelText('Discount code'), code)
    await user.click(screen.getByRole('button', { name: 'Apply' }))
  }

  it('is applied by the server, used in the order and can be removed', async () => {
    const { api, user } = await openCheckout()
    await apply(user, 'NOIR10')
    await waitFor(() => expect(total()).toHaveTextContent('295'))

    await user.click(screen.getByRole('button', { name: /remove/i }))
    await waitFor(() => expect(total()).toHaveTextContent('325'))

    await apply(user, 'NOIR10')
    await waitFor(() => expect(total()).toHaveTextContent('295'))
    await user.click(screen.getByRole('button', { name: 'Continue to payment' }))
    await waitFor(() => expect(api.to('POST', '/orders/')[0]?.body.discount_code).toBe('NOIR10'))
  })

  it('that is refused shows the reason and the totals without it', async () => {
    const { user } = await openCheckout()
    await apply(user, 'OLD')
    expect(await screen.findByText('This discount code has expired.')).toBeInTheDocument()
    expect(total()).toHaveTextContent('325')
  })

  it('typed but not applied stops the order', async () => {
    const { api, user } = await openCheckout()
    await user.type(screen.getByLabelText('Discount code'), 'NOIR10')
    await user.click(screen.getByRole('button', { name: 'Continue to payment' }))
    expect(await screen.findByText(/Apply this code, or clear the field/)).toBeInTheDocument()
    expect(api.to('POST', '/orders/')).toEqual([])
  })

  it('used up before the order is placed is never charged silently', async () => {
    const { api, user } = await openCheckout({
      'POST /orders/': new Reply(400, { discount_code: ['Used up.'], code: 'discount_used_up' }),
    })
    await apply(user, 'NOIR10')
    await waitFor(() => expect(total()).toHaveTextContent('295'))
    api.answers['POST /orders/quote/'] = ({ body }: Call) =>
      body.discount_code ? new Reply(400, { discount_code: ['Used up.'], code: 'discount_used_up' }) : quoteOf()
    await user.click(screen.getByRole('button', { name: 'Continue to payment' }))
    await waitFor(() => expect(total()).toHaveTextContent('325'))
    expect(api.to('POST', '/orders/')).toHaveLength(1)
    expect(window.location.pathname).toBe('/checkout')
  })
})

describe('order confirmation', () => {
  it('waits for the server: the browser never decides that an order is paid', async () => {
    fakeApi({ ...SESSION, [`GET /orders/${ORDER.number}/`]: { ...ORDER, refunds: [] } })
    await open(`/checkout/confirmation/${ORDER.number}`)
    const main = within(await screen.findByRole('main'))
    await main.findAllByText(new RegExp(ORDER.number))
    expect(main.getByText(/waiting for the payment confirmation/)).toBeInTheDocument()
    expect(main.queryByText(/payment is confirmed/)).not.toBeInTheDocument()
  })

  it("another customer's order is not found", async () => {
    fakeApi(SESSION)
    await open('/checkout/confirmation/MN-OTHER')
    expect(await screen.findByText(/not found/i)).toBeInTheDocument()
  })
})
