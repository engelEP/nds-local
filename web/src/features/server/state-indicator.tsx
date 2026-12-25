import { CircleCheck, CircleHelp, CircleX } from 'lucide-react'
import { cn } from '@/shared/lib/cn'

interface StateIndicatorProps {
  /** Undefined when there is no current answer to go by. */
  ok: boolean | undefined
  yes: string
  no?: string
}

export function StateIndicator({ ok, yes, no }: StateIndicatorProps) {
  const [Icon, color, text] =
    ok === undefined
      ? [CircleHelp, 'text-muted-foreground', 'Sin respuesta']
      : ok
        ? [CircleCheck, 'text-ok', yes]
        : [CircleX, 'text-destructive', no]
  return (
    <span className={cn('inline-flex items-center gap-1.5 align-bottom font-semibold', color)}>
      <Icon className="size-4" aria-hidden />
      {text}
    </span>
  )
}
