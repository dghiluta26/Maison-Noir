import { StatusMessage } from '../ui/StatusMessage'

export function AdminLoading({ label }: { label: string }) {
  return (
    <p role="status" className="py-20 text-center text-sm text-espresso-soft">
      {label}
    </p>
  )
}

export function AdminError({ title, onRetry }: { title: string; onRetry: () => void }) {
  return (
    <StatusMessage
      role="alert"
      title={title}
      action={
        <button type="button" className="btn-outline" onClick={onRetry}>
          Try again
        </button>
      }
    >
      Please check your connection and try again.
    </StatusMessage>
  )
}
