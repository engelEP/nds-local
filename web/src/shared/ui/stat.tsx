import type { ReactNode } from 'react'
import { cn } from '@/shared/lib/cn'

/** A label and its value, inside a `dl`. */
export function Stat({ label, value, className }: { label: string; value: ReactNode; className?: string }) {
  return (
    <div>
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className={cn('font-mono', className)}>{value}</dd>
    </div>
  )
}
