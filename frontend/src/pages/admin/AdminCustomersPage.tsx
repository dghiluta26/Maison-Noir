import { Link } from 'react-router'
import { AdminSearch } from '../../components/admin/AdminSearch'
import { AdminError, AdminLoading } from '../../components/admin/AdminStates'
import { Pagination } from '../../components/catalog/Pagination'
import { StatusMessage } from '../../components/ui/StatusMessage'
import { useAsync } from '../../hooks/useAsync'
import { useListParams } from '../../hooks/useListParams'
import { ADMIN_CUSTOMERS_PAGE_SIZE, getAdminCustomers } from '../../services/adminCustomerService'
import { isNotFound, isUnauthorized } from '../../services/errors'
import type { AdminCustomer } from '../../types/admin'
import { formatDate } from '../../utils/orders'

/** Customer accounts, newest first. Read-only; search and page are kept in the URL. */
export function AdminCustomersPage() {
  const list = useListParams()
  const { page } = list
  const search = list.get('search')
  const customers = useAsync(() => getAdminCustomers(search, page), [search, page])

  // 401: <RequireAuth> redirects to the sign-in page.
  if (customers.status === 'error' && isUnauthorized(customers.error)) return null

  return (
    <>
      <title>Customers — MAISON NOIR administration</title>
      <p className="eyebrow">Administration</p>
      <div className="mt-2 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h1 className="text-4xl sm:text-5xl">Customers</h1>
        {customers.status === 'success' && (
          <p aria-live="polite" className="text-sm text-espresso-soft">
            {customers.data.count} {customers.data.count === 1 ? 'customer' : 'customers'}
          </p>
        )}
      </div>

      <div className="my-6">
        <AdminSearch
          label="Search customers"
          placeholder="Email or name"
          value={search}
          onSearch={(term) => list.update({ search: term })}
        />
      </div>

      {customers.status === 'loading' && <AdminLoading label="Loading customers…" />}
      {customers.status === 'error' &&
        (isNotFound(customers.error) ? (
          <StatusMessage
            title="This page does not exist"
            action={
              <Link to={list.pageLink(1)} className="btn-outline">
                Go to the first page
              </Link>
            }
          />
        ) : (
          <AdminError title="We couldn't load the customers" onRetry={customers.retry} />
        ))}
      {customers.status === 'success' &&
        (customers.data.results.length === 0 ? (
          <StatusMessage title="No customers found">No customer matches this search.</StatusMessage>
        ) : (
          <>
            <ul className="space-y-3">
              {customers.data.results.map((customer) => (
                <li key={customer.id}>
                  <CustomerRow customer={customer} />
                </li>
              ))}
            </ul>
            <Pagination
              page={page}
              totalPages={Math.ceil(customers.data.count / ADMIN_CUSTOMERS_PAGE_SIZE)}
              pageLink={list.pageLink}
            />
          </>
        ))}
    </>
  )
}

function CustomerRow({ customer }: { customer: AdminCustomer }) {
  return (
    <div className="grid gap-3 border border-line bg-ivory p-5 md:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)_minmax(0,1fr)_6rem] md:items-center md:gap-6">
      <div className="min-w-0">
        <h2 className="text-xl break-words">
          {customer.first_name} {customer.last_name}
        </h2>
        <p className="text-xs break-all text-espresso-soft">{customer.email}</p>
        {customer.phone_number && <p className="text-xs text-espresso-soft">{customer.phone_number}</p>}
      </div>
      <div className="text-xs text-espresso-soft">
        <p>Joined {formatDate(customer.date_joined)}</p>
        {!customer.is_active && <p className="font-semibold text-burgundy">Inactive account</p>}
      </div>
      <p className="text-sm">
        {customer.order_count} {customer.order_count === 1 ? 'order' : 'orders'}
        <span className="text-xs text-espresso-soft">
          {' '}
          · {customer.paid_order_count} paid · {customer.address_count}{' '}
          {customer.address_count === 1 ? 'address' : 'addresses'}
        </span>
      </p>
      <p className="text-xs md:text-right">
        {customer.order_count > 0 && (
          <Link
            to={`/admin/orders?search=${encodeURIComponent(customer.email)}`}
            aria-label={`View the orders of ${customer.email}`}
            className="text-burgundy hover:underline"
          >
            View orders
          </Link>
        )}
      </p>
    </div>
  )
}
