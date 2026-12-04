import { describe, expect, it } from 'vitest'
import { ApiError } from '../../src/services/errors'
import { validateAddress } from '../../src/utils/addressForm'
import { redirectTarget, toFormFeedback, validateLogin, validateRegister } from '../../src/utils/authForms'
import { changeFilters, readFilters } from '../../src/utils/catalogueFilters'
import { toDiscountPayload, toDiscountValues, validateDiscount } from '../../src/utils/discountForm'
import { discountError } from '../../src/utils/discounts'

const REGISTER = {
  first_name: 'Ana', last_name: 'Pop', email: 'ana@shop.example', phone_number: '',
  password: 'Parfum-de-nuit-26', password_confirm: 'Parfum-de-nuit-26',
}
const ADDRESS = {
  label: '', full_name: 'Ana Pop', phone: '+40 712 345 678', street: 'Str. Unirii 10', street_line2: '',
  city: 'Craiova', county: 'Dolj', postal_code: '200585',
}

describe('sign in and register', () => {
  it('accepts valid values', () => {
    expect(validateRegister(REGISTER)).toEqual({})
    expect(validateLogin({ email: 'ana@shop.example', password: 'x' })).toEqual({})
  })

  it.each([
    [{ email: 'ana' }, 'email'],
    [{ first_name: '  ' }, 'first_name'],
    [{ password: 'short', password_confirm: 'short' }, 'password'],
    [{ password: '12345678', password_confirm: '12345678' }, 'password'],
    [{ password_confirm: 'different' }, 'password_confirm'],
  ])('refuses %o', (changes, field) => {
    expect(Object.keys(validateRegister({ ...REGISTER, ...changes }))).toEqual([field])
  })

  it.each([
    ['/checkout', '/checkout'],
    ['/products?page=2', '/products?page=2'],
    ['//evil.example', '/'],
    ['https://evil.example', '/'],
    ['/login', '/'],
    [undefined, '/'],
  ])('after signing in, %s leads to %s', (from, target) => {
    expect(redirectTarget({ from })).toBe(target)
  })

  it('shows server errors under their fields', () => {
    expect(toFormFeedback(new ApiError('', 400, { email: ['Taken.'], non_field_errors: ['Wrong.'] }))).toEqual({
      fields: { email: 'Taken.' },
      message: 'Wrong.',
    })
    expect(toFormFeedback(new ApiError('', 0)).message).toMatch(/could not reach the server/)
    expect(toFormFeedback(new ApiError('secret', 500)).message).toBe('Something went wrong. Please try again.')
  })
})

describe('address', () => {
  it.each([
    [{}, []],
    [{ phone: '123' }, ['phone']],
    [{ postal_code: '20058' }, ['postal_code']],
    [{ postal_code: '20058a' }, ['postal_code']],
    [{ city: '', county: '' }, ['city', 'county']],
  ])('%o', (changes, fields) => {
    expect(Object.keys(validateAddress({ ...ADDRESS, ...changes }))).toEqual(fields)
  })
})

describe('filters in the URL', () => {
  it('reads known values and ignores the others', () => {
    const read = (query: string) => readFilters(new URLSearchParams(query))
    expect(read('search= rose &min_price=100&max_price=200&availability=in_stock&ordering=-price&page=3')).toMatchObject({
      search: 'rose', min_price: 100, max_price: 200, availability: 'in_stock', ordering: '-price', page: 3,
    })
    expect(read('min_price=abc&page=-1').min_price).toBeUndefined()
    expect(read('min_price=abc&page=-1').page).toBe(1)
    expect(read('availability=maybe').availability).not.toBe('maybe')
    expect(read('ordering=toString').ordering).not.toBe('toString')
  })

  it('a changed filter goes back to the first page and keeps the others', () => {
    const next = changeFilters(new URLSearchParams('page=4&category=candles'), { search: 'noir' })
    expect(next.toString()).toBe('category=candles&search=noir')
    expect(changeFilters(next, { search: '' }).toString()).toBe('category=candles')
  })
})

describe('discount codes', () => {
  const values = {
    ...toDiscountValues(), code: 'noir 10', value: '12,5', expires_at: '2099-01-01T10:00', max_uses: '5',
  }

  it('are normalized for the server', () => {
    expect(validateDiscount(values)).toEqual({})
    expect(toDiscountPayload(values)).toMatchObject({ code: 'NOIR10', value: '12.5', max_uses: 5, is_active: true })
  })

  it.each([
    [{ code: 'N%' }, 'code'],
    [{ value: '0' }, 'value'],
    [{ value: '101' }, 'value'],
    [{ expires_at: '' }, 'expires_at'],
    [{ max_uses: '0' }, 'max_uses'],
    [{ max_uses: '1.5' }, 'max_uses'],
  ])('refuses %o', (changes, field) => {
    expect(Object.keys(validateDiscount({ ...values, ...changes }))).toEqual([field])
  })

  it('a fixed amount may be above 100', () => {
    expect(validateDiscount({ ...values, type: 'fixed', value: '150' })).toEqual({})
  })

  it('tells apart a refused code and another error', () => {
    expect(discountError(new ApiError('', 400, { discount_code: ['Expired.'] }, 'discount_expired'))).toBe('Expired.')
    expect(discountError(new ApiError('', 409, {}, 'nothing_to_pay'))).toMatch(/nothing to pay/)
    expect(discountError(new ApiError('', 409, {}, 'cart_not_ready'))).toBeNull()
  })
})
