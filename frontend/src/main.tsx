import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router/dom'
import { AuthProvider } from './context/AuthProvider'
import { CartProvider } from './context/CartProvider'
import { FavouritesProvider } from './context/FavouritesProvider'
import { router } from './router'
import './styles/index.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AuthProvider>
      <CartProvider>
        <FavouritesProvider>
          <RouterProvider router={router} />
        </FavouritesProvider>
      </CartProvider>
    </AuthProvider>
  </StrictMode>,
)
