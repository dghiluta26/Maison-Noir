import { createBrowserRouter, Navigate } from 'react-router'
import { RequireAuth } from './components/auth/RequireAuth'
import { Layout } from './components/layout/Layout'
import { AccountPage } from './pages/AccountPage'
import { CartPage } from './pages/CartPage'
import { CheckoutPage } from './pages/CheckoutPage'
import { LoginPage } from './pages/auth/LoginPage'
import { RegisterPage } from './pages/auth/RegisterPage'
import { CataloguePage } from './pages/CataloguePage'
import { HomePage } from './pages/HomePage'
import { NotFoundPage } from './pages/NotFoundPage'
import { ProductDetailPage } from './pages/ProductDetailPage'
import { RouteErrorPage } from './pages/RouteErrorPage'

export const router = createBrowserRouter([
  {
    path: '/',
    Component: Layout,
    ErrorBoundary: RouteErrorPage,
    children: [
      { index: true, Component: HomePage },
      { path: 'products', Component: CataloguePage },
      { path: 'products/:slug', Component: ProductDetailPage },
      { path: 'cart', Component: CartPage },
      { path: 'login', Component: LoginPage },
      { path: 'register', Component: RegisterPage },
      {
        // Pages that need a logged-in user.
        Component: RequireAuth,
        children: [
          { path: 'checkout', Component: CheckoutPage },
          { path: 'account', Component: AccountPage },
          { path: 'account/addresses', element: <Navigate to="/account?tab=addresses" replace /> },
        ],
      },
      { path: '*', Component: NotFoundPage },
    ],
  },
])
