import type { ComponentProps, FormEventHandler, ReactNode } from 'react'
import { cn } from '@/shared/lib/cn'
import { Field } from './field'

type FieldFormProps = ComponentProps<typeof Field> & {
  /** The submit button. */
  action: ReactNode
  onSubmit: FormEventHandler
  noValidate?: boolean
  formClassName?: string
}

/** A form of one field with its button beside it. */
export function FieldForm({ action, onSubmit, noValidate, formClassName, className, ...field }: FieldFormProps) {
  return (
    <form onSubmit={onSubmit} noValidate={noValidate} className={cn('flex flex-wrap items-start gap-2', formClassName)}>
      <Field className={cn('min-w-0 flex-1', className)} {...field} />
      {/* Level with the input, below its label. */}
      <div className="flex sm:mt-[1.625rem]">{action}</div>
    </form>
  )
}
