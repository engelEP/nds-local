import { AlertDialog } from 'radix-ui'
import { useRef, useState, type ReactNode, type RefObject } from 'react'
import { ERROR_CODE, errorMessage, isApiError } from '@/shared/api/client'
import { Button } from './button'
import { FormError } from './form-error'

interface ConfirmDialogProps {
  trigger: ReactNode
  title: string
  description: ReactNode
  confirmLabel: string
  destructive?: boolean
  onConfirm: () => Promise<unknown>
  /** Run on closing after the action failed because its target no longer exists. */
  onGone?: () => unknown
  /** Takes the focus after the action, which may remove the trigger. */
  returnFocus?: RefObject<HTMLElement | null>
}

/** Asks before an action, stays open while it runs and shows why it failed. */
export function ConfirmDialog(props: ConfirmDialogProps) {
  const { trigger, title, description, confirmLabel, destructive, onConfirm, onGone, returnFocus } = props
  const [open, setOpen] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>()
  // Whether closing leaves behind something that was done.
  const acted = useRef(false)

  async function confirm() {
    setPending(true)
    setError(undefined)
    acted.current = true
    try {
      await onConfirm()
      setOpen(false)
    } catch (cause) {
      acted.current = false
      setError(cause)
    } finally {
      setPending(false)
    }
  }

  return (
    <AlertDialog.Root
      open={open}
      onOpenChange={(next) => {
        if (pending) return
        if (next) acted.current = false
        else if (onGone && isApiError(error, ERROR_CODE.notFound)) {
          acted.current = true
          onGone()
        }
        setError(undefined)
        setOpen(next)
      }}
    >
      <AlertDialog.Trigger asChild>{trigger}</AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-40 bg-black/55" />
        <AlertDialog.Content
          onCloseAutoFocus={(event) => {
            if (!acted.current || !returnFocus) return
            event.preventDefault()
            returnFocus.current?.focus({ preventScroll: true })
          }}
          className="fixed top-1/2 left-1/2 z-50 max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-lg border-2 border-frame bg-card p-5 shadow-xl">
          <AlertDialog.Title className="text-lg font-bold">{title}</AlertDialog.Title>
          <AlertDialog.Description asChild>
            <div className="mt-2 grid gap-2 break-words">{description}</div>
          </AlertDialog.Description>
          {error !== undefined && <FormError className="mt-3">{errorMessage(error)}</FormError>}
          <div className="mt-5 flex flex-wrap justify-end gap-2">
            <AlertDialog.Cancel asChild>
              <Button variant="outline" disabled={pending}>
                Cancelar
              </Button>
            </AlertDialog.Cancel>
            <Button variant={destructive ? 'destructive' : 'default'} pending={pending} onClick={() => void confirm()}>
              {confirmLabel}
            </Button>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}
