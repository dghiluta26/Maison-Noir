import { createBrowserRouter, Navigate } from 'react-router'
import { AdminLayout } from './components/admin/AdminLayout'
import { CATEGORIES, COLLECTIONS } from './components/admin/groupKinds'
import { RequireAdmin } from './components/auth/RequireAdmin'
import { RequireAuth } from './components/auth/RequireAuth'
import { Layout } from './components/layout/Layout'
import { AccountPage } from './pages/AccountPage'
import { AdminCustomersPage } from './pages/admin/AdminCustomersPage'
import { AdminDashboardPage } from './pages/admin/AdminDashboardPage'
import { AdminDiscountPage, AdminNewDiscountPage } from './pages/admin/AdminDiscountPage'
import { AdminDiscountsPage } from './pages/admin/AdminDiscountsPage'
import { AdminGroupPage, AdminNewGroupPage } from './pages/admin/AdminGroupPage'
import { AdminGroupsPage } from './pages/admin/AdminGroupsPage'
import { AdminOrderPage } from './pages/admin/AdminOrderPage'
import { AdminOrdersPage } from './pages/admin/AdminOrdersPage'
import { AdminNewProductPage, AdminProductPage } from './pages/admin/AdminProductPage'
import { AdminProductsPage } from './pages/admin/AdminProductsPage'
import { AdminReviewsPage } from './pages/admin/AdminReviewsPage'
import { CartPage } from './pages/CartPage'
import { CheckoutPage } from './pages/CheckoutPage'
import { ConfirmationPage } from './pages/ConfirmationPage'
import { LoginPage } from './pages/auth/LoginPage'
import { RegisterPage } from './pages/auth/RegisterPage'
import { CataloguePage } from './pages/CataloguePage'
import { CollectionPage } from './pages/CollectionPage'
import { CollectionsPage } from './pages/CollectionsPage'
import { HomePage } from './pages/HomePage'
import { NotFoundPage } from './pages/NotFoundPage'
import { OrderDetailPage } from './pages/OrderDetailPage'
import { OrdersPage } from './pages/OrdersPage'
import { PaymentPage } from './pages/PaymentPage'
import { ProductDetailPage } from './pages/ProductDetailPage'
import { RefundsPage } from './pages/RefundsPage'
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
      { path: 'collections', Component: CollectionsPage },
      { path: 'collections/:slug', Component: CollectionPage },
      { path: 'cart', Component: CartPage },
      { path: 'login', Component: LoginPage },
      { path: 'register', Component: RegisterPage },
      {
        // Pages that need a logged-in user.
        Component: RequireAuth,
        children: [
          { path: 'checkout', Component: CheckoutPage },
          { path: 'checkout/payment/:number', Component: PaymentPage },
          { path: 'checkout/confirmation/:number', Component: ConfirmationPage },
          { path: 'account', Component: AccountPage },
          { path: 'account/orders', Component: OrdersPage },
          { path: 'account/orders/:number', Component: OrderDetailPage },
          { path: 'account/refunds', Component: RefundsPage },
          { path: 'account/favourites', element: <Navigate to="/account?tab=favourites" replace /> },
          { path: 'account/addresses', element: <Navigate to="/account?tab=addresses" replace /> },
        ],
      },
      { path: '*', Component: NotFoundPage },
    ],
  },
  {
    // Administration: its own layout, only for administrators.
    path: '/admin',
    Component: RequireAuth,
    ErrorBoundary: RouteErrorPage,
    children: [
      {
        Component: RequireAdmin,
        children: [
          {
            Component: AdminLayout,
            children: [
              { index: true, Component: AdminDashboardPage },
              { path: 'customers', Component: AdminCustomersPage },
              { path: 'orders', Component: AdminOrdersPage },
              { path: 'orders/:number', Component: AdminOrderPage },
              { path: 'products', Component: AdminProductsPage },
              { path: 'products/new', Component: AdminNewProductPage },
              { path: 'products/:slug', Component: AdminProductPage },
              { path: 'discounts', Component: AdminDiscountsPage },
              { path: 'discounts/new', Component: AdminNewDiscountPage },
              { path: 'discounts/:id', Component: AdminDiscountPage },
              { path: 'reviews', Component: AdminReviewsPage },
              { path: 'categories', element: <AdminGroupsPage key="categories" kind={CATEGORIES} /> },
              { path: 'categories/new', element: <AdminNewGroupPage key="categories" kind={CATEGORIES} /> },
              { path: 'categories/:slug', element: <AdminGroupPage key="categories" kind={CATEGORIES} /> },
              { path: 'collections', element: <AdminGroupsPage key="collections" kind={COLLECTIONS} /> },
              { path: 'collections/new', element: <AdminNewGroupPage key="collections" kind={COLLECTIONS} /> },
              { path: 'collections/:slug', element: <AdminGroupPage key="collections" kind={COLLECTIONS} /> },
              { path: '*', Component: NotFoundPage },
            ],
          },
        ],
      },
    ],
  },
])
