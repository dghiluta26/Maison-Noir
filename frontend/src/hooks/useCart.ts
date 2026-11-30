import { useContext } from 'react'
import { CartContext, type CartContextValue } from '../context/cartContext'

/** Current shopping bag and its actions. Must be used inside <CartProvider>. */
export function useCart(): CartContextValue {
  const context = useContext(CartContext)
  if (!context) {
    throw new Error('useCart must be used inside <CartProvider>.')
  }
  return context
}
