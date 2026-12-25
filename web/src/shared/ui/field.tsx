import { useId, type ComponentProps, type ReactNode } from 'react'
import { cn } from '@/shared/lib/cn'
import { FormError } from './form-error'
import { Input } from './input'
import { Label } from './label'

type FieldProps = ComponentProps<typeof Input> & {
  label: string
  hint?: ReactNode
  error?: string
}

/** A labelled input with its hint and error tied to it for screen readers. */
export function Field({ label, hint, error, className, ...props }: FieldProps) {
  const id = useId()
  const hintId = `${id}-hint`
  const errorId = `${id}-error`
  return (
    <div className={cn('grid content-start gap-1.5', className)}>
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={cn(hint && hintId, error && errorId) || undefined}
        {...props}
      />
      {hint && (
        <p id={hintId} className="text-sm text-muted-foreground">
          {hint}
        </p>
      )}
      {error && (
        <FormError id={errorId} className="text-sm">
          {error}
        </FormError>
      )}
    </div>
  )
}
