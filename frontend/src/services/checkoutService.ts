/**
 * Checkout service: the ONLY place the UI talks to the checkout API.
 *
 *   GET  /api/delivery-methods/   public: active delivery methods
 *   POST /api/orders/quote/       totals of the customer's cart
 *   POST /api/orders/             create a New / Unpaid order
 *
 * Only ids are sent; the server calculates every amount. Failures are raised as
 * ApiError: 400 = invalid address or delivery method, 409 = the cart is empty or
 * a product is no longer available in the chosen quantity.
 */
import type { CheckoutQuote, DeliveryMethod, Order, OrderPayload } from '../types/checkout'
import { apiRequest } from './apiClient'
import { authRequest } from './authService'

export function getDeliveryMethods(): Promise<DeliveryMethod[]> {
  return apiRequest<DeliveryMethod[]>('/delivery-methods/')
}

export function quoteCheckout(deliveryMethodId: number): Promise<CheckoutQuote> {
  return authRequest<CheckoutQuote>('/orders/quote/', {
    method: 'POST',
    body: { delivery_method_id: deliveryMethodId },
  })
}

/** Repeating an unchanged request returns the same unpaid order. */
export function createOrder(payload: OrderPayload): Promise<Order> {
  return authRequest<Order>('/orders/', { method: 'POST', body: payload })
}
