import { useId, type ReactNode, type Ref } from 'react'
import { cn } from '@/shared/lib/cn'

interface PanelProps {
  title: ReactNode
  /** Lets the focus be sent to the title, when what had it is removed. */
  titleRef?: Ref<HTMLHeadingElement>
  actions?: ReactNode
  children: ReactNode
  className?: string
}

/** One "screen": a framed block with a title bar. Panels are never nested. */
export function Panel({ title, titleRef, actions, children, className }: PanelProps) {
  const id = useId()
  return (
    <section aria-labelledby={id} className={cn('min-w-0 rounded-lg border-2 border-frame bg-card', className)}>
      <header className="flex flex-wrap items-center justify-between gap-2 rounded-t-[0.3rem] border-b-2 border-frame bg-muted px-3 py-2 sm:px-4">
        <h2 ref={titleRef} tabIndex={titleRef ? -1 : undefined} id={id} className="flex min-w-0 flex-wrap items-center gap-2 text-base font-bold break-words">
          {title}
        </h2>
        {actions}
      </header>
      <div className="p-3 sm:p-4">{children}</div>
    </section>
  )
}
