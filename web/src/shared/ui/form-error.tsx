import type { ComponentProps } from 'react'
import { cn } from '@/shared/lib/cn'

/** Why something failed, announced as it appears. */
export function FormError({ className, ...props }: ComponentProps<'p'>) {
  return <p role="alert" className={cn('font-semibold text-destructive', className)} {...props} />
}
