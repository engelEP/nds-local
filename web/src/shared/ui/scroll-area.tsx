import { useEffect, useRef, type ReactNode } from 'react'
import { cn } from '@/shared/lib/cn'

interface ScrollAreaProps {
  /** Names the region for who reaches it with the keyboard. */
  label: string
  /** Back to the top when this changes: other content is being shown. */
  resetKey?: string | number
  /** Gives the maximum height. */
  className?: string
  children: ReactNode
}

/** Long content that scrolls inside its own frame. It takes the focus, so the arrow keys move it. */
export function ScrollArea({ label, resetKey, className, children }: ScrollAreaProps) {
  const area = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (area.current) area.current.scrollTop = 0
  }, [resetKey])
  return (
    <div
      ref={area}
      role="region"
      aria-label={label}
      tabIndex={0}
      className={cn('overflow-y-auto overscroll-contain rounded-md border border-frame px-3', className)}
    >
      {children}
    </div>
  )
}
