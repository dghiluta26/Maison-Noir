import { useEffect, useId, useRef, type ReactNode } from 'react'

interface ConfirmDialogProps {
  title: string
  children: ReactNode
  confirmLabel: string
  busy?: boolean
  onConfirm: () => void
  onClose: () => void
}

/** Modal confirmation. The browser keeps the focus inside, and Escape closes it. */
export function ConfirmDialog({ title, children, confirmLabel, busy = false, onConfirm, onClose }: ConfirmDialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
    return () => dialog?.close()
  }, [])

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) onClose()
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-md border border-line bg-ivory p-6 text-espresso backdrop:bg-espresso/60 sm:p-8"
    >
      <h2 id={titleId} className="text-2xl break-words">
        {title}
      </h2>
      <div className="mt-3 text-sm leading-relaxed break-words text-espresso-soft">{children}</div>
      <div className="mt-6 flex flex-col gap-3 sm:flex-row-reverse">
        <button type="button" className="btn-primary" disabled={busy} onClick={onConfirm}>
          {busy ? 'Please wait…' : confirmLabel}
        </button>
        <button type="button" className="btn-outline" disabled={busy} autoFocus onClick={onClose}>
          Back
        </button>
      </div>
    </dialog>
  )
}
