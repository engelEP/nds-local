import type { RefObject } from 'react'
import { useResetClock } from '@/shared/api/clock'
import { announce } from '@/shared/lib/feedback'
import { rescueFocus } from '@/shared/lib/focus'
import { Button } from './button'

interface ResetClockButtonProps {
  className?: string
  disabled?: boolean
  /** Where the focus goes: in real time the button is disabled or gone. */
  returnFocus: RefObject<HTMLElement | null>
}

export function ResetClockButton({ className, disabled, returnFocus }: ResetClockButtonProps) {
  const reset = useResetClock()
  return (
    <Button
      variant="outline"
      className={className}
      disabled={disabled}
      pending={reset.isPending}
      onClick={(event) => {
        const button = event.currentTarget
        void announce(reset.mutateAsync(undefined), 'Reloj en hora real').then(() => rescueFocus(returnFocus, button))
      }}
    >
      Volver a la hora real
    </Button>
  )
}
