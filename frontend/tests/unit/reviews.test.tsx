import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CUSTOMER, fakeApi, open, PRODUCT, Reply, VISITOR } from './store'

const REVIEWS = `/products/${PRODUCT.slug}/reviews/`
const REVIEW = { id: 1, author: 'Ana P.', rating: 4, comment: 'Superb', created_at: '2026-12-01T10:00:00Z', is_hidden: false }
const page = {
  [`GET /products/${PRODUCT.slug}/`]: PRODUCT,
  [`GET ${REVIEWS}`]: { count: 0, next: null, previous: null, results: [] },
}
const can = { review: null, can_review: true, reason: null }

describe('reviews', () => {
  it('visitors are asked to sign in', async () => {
    fakeApi({ ...VISITOR, ...page })
    await open(`/products/${PRODUCT.slug}`)
    expect(await screen.findByText(/Did you buy this product/)).toBeInTheDocument()
  })

  it('customers who did not buy the product cannot write one', async () => {
    fakeApi({ ...CUSTOMER, ...page, [`GET ${REVIEWS}mine/`]: { review: null, can_review: false, reason: 'not_verified_buyer' } })
    await open(`/products/${PRODUCT.slug}`)
    expect(await screen.findByText(/Reviews come from customers who bought/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Publish review' })).not.toBeInTheDocument()
  })

  it('buyers choose a rating and publish', async () => {
    const api = fakeApi({ ...CUSTOMER, ...page, [`GET ${REVIEWS}mine/`]: can, [`POST ${REVIEWS}`]: new Reply(201, REVIEW) })
    const user = await open(`/products/${PRODUCT.slug}`)
    await user.click(await screen.findByRole('button', { name: 'Publish review' }))
    expect(screen.getByText('Please choose a rating.')).toBeInTheDocument()

    await user.click(screen.getByRole('radio', { name: /^4/ }))
    await user.type(screen.getByLabelText(/Your review/), ' Superb ')
    await user.click(screen.getByRole('button', { name: 'Publish review' }))
    expect(await screen.findByText(/Thank you for your review/)).toBeInTheDocument()
    expect(api.to('POST', REVIEWS)[0].body).toEqual({ rating: 4, comment: 'Superb' })
  })

  it('a comment is shown as text, never as HTML', async () => {
    const comment = '<img src=x onerror=alert(1)>'
    fakeApi({ ...VISITOR, ...page, [`GET ${REVIEWS}`]: { count: 1, next: null, previous: null, results: [{ ...REVIEW, comment }] } })
    await open(`/products/${PRODUCT.slug}`)
    expect(await screen.findByText(comment)).toBeInTheDocument()
  })
})
