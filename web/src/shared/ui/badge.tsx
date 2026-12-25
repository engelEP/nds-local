import type { ComponentProps } from 'react'
import { cn } from '@/shared/lib/cn'

export function Badge({ className, ...props }: ComponentProps<'span'>) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-sm border border-current px-1.5 text-xs leading-5 font-bold text-primary-text',
        className,
      )}
      {...props}
    />
  )
}
