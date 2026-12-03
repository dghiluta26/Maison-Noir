import { Link } from 'react-router'
import { OrderStatusBadge } from '../../components/account/OrderParts'
import { AdminSearch } from '../../components/admin/AdminSearch'
import { AdminError, AdminLoading } from '../../components/admin/AdminStates'
import { Pagination } from '../../components/catalog/Pagination'
import { StatusMessage } from '../../components/ui/StatusMessage'
import { useAsync } from '../../hooks/useAsync'
import { useListParams } from '../../hooks/useListParams'
import { isNotFound, isUnauthorized } from '../../services/errors'
import { ADMIN_ORDERS_PAGE_SIZE, getAdminOrders } from '../../services/adminOrderService'
import type { AdminOrderSummary } from '../../types/admin'
import { formatPrice } from '../../utils/format'
import { formatDate } from '../../utils/orders'

const FILTERS = [
  { label: 'All', status: '', payment_status: '' },
  { label: 'New', status: 'new', payment_status: '' },
  { label: 'Paid', status: 'paid', payment_status: '' },
  { label: 'Shipped', status: 'shipped', payment_status: '' },
  { label: 'Delivered', status: 'delivered', payment_status: '' },
  { label: 'Cancelled', status: 'cancelled', payment_status: '' },
  { label: 'Refund pending', status: '', payment_status: 'refund_pending' },
]

/** Orders of all customers, newest first. Filter, search and page are kept in the URL. */
export function AdminOrdersPage() {
  const list = useListParams()
  const { page } = list
  const search = list.get('search')
  const status = list.get('status')
  const paymentStatus = list.get('payment_status')
  const orders = useAsync(
    () => getAdminOrders({ search, status, payment_status: paymentStatus, page }),
    [search, status, paymentStatus, page],
  )

  // 401: <RequireAuth> redirects to the sign-in page.
  if (orders.status === 'error' && isUnauthorized(orders.error)) return null

  return (
    <>
      <title>Orders — MAISON NOIR administration</title>
      <p className="eyebrow">Administration</p>
      <div className="mt-2 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h1 className="text-4xl sm:text-5xl">Orders</h1>
        {orders.status === 'success' && (
          <p aria-live="polite" className="text-sm text-espresso-soft">
            {orders.data.count} {orders.data.count === 1 ? 'order' : 'orders'}
          </p>
        )}
      </div>

      <nav aria-label="Order status" className="-mx-4 mt-8 overflow-x-auto px-4 sm:mx-0 sm:px-0">
        <ul className="flex min-w-max gap-6 border-b border-line">
          {FILTERS.map((filter) => {
            const active = filter.status === status && filter.payment_status === paymentStatus
            return (
              <li key={filter.label}>
                <Link
                  to={list.linkTo({ status: filter.status, payment_status: filter.payment_status })}
                  aria-current={active ? 'page' : undefined}
                  className={`-mb-px inline-block border-b-2 pb-3 text-xs font-semibold tracking-[0.14em] uppercase ${
                    active ? 'border-burgundy text-espresso' : 'border-transparent text-espresso-soft hover:text-burgundy'
                  }`}
                >
                  {filter.label}
                </Link>
              </li>
            )
          })}
        </ul>
      </nav>

      <div className="my-6">
        <AdminSearch
          label="Search orders"
          placeholder="Number, email or name"
          value={search}
          onSearch={(term) => list.update({ search: term })}
        />
      </div>

      {orders.status === 'loading' && <AdminLoading label="Loading orders…" />}
      {orders.status === 'error' &&
        (isNotFound(orders.error) ? (
          <StatusMessage
            title="This page does not exist"
            action={
              <Link to={list.pageLink(1)} className="btn-outline">
                Go to the first page
              </Link>
            }
          />
        ) : (
          <AdminError title="We couldn't load the orders" onRetry={orders.retry} />
        ))}
      {orders.status === 'success' &&
        (orders.data.results.length === 0 ? (
          <StatusMessage title="No orders found">No order matches this filter and search.</StatusMessage>
        ) : (
          <>
            <ul className="space-y-3">
              {orders.data.results.map((order) => (
                <li key={order.number}>
                  <OrderRow order={order} />
                </li>
              ))}
            </ul>
            <Pagination
              page={page}
              totalPages={Math.ceil(orders.data.count / ADMIN_ORDERS_PAGE_SIZE)}
              pageLink={list.pageLink}
            />
          </>
        ))}
    </>
  )
}

function OrderRow({ order }: { order: AdminOrderSummary }) {
  return (
    <Link
      to={`/admin/orders/${order.number}`}
      className="grid gap-3 border border-line bg-ivory p-5 transition-colors hover:border-burgundy md:grid-cols-[minmax(0,1.2fr)_minmax(0,1.5fr)_10rem_6rem] md:items-center md:gap-6"
    >
      <span className="min-w-0">
        <span className="block font-serif text-xl break-words">{order.number}</span>
        <span className="block text-xs text-espresso-soft">{formatDate(order.created_at)}</span>
      </span>
      <span className="min-w-0 text-sm">
        <span className="block break-words">{order.shipping_full_name}</span>
        <span className="block text-xs break-all text-espresso-soft">{order.customer_email}</span>
      </span>
      <span>
        <OrderStatusBadge order={{ ...order, refunds: [] }} />
      </span>
      <span className="text-sm md:text-right">
        <span className="font-semibold md:block">{formatPrice(order.total)}</span>
        <span className="ml-3 text-xs text-espresso-soft md:ml-0">
          {order.item_count} {order.item_count === 1 ? 'item' : 'items'}
        </span>
      </span>
    </Link>
  )
}
