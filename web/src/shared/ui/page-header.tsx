import type { ReactNode } from 'react'
import { useTitle } from '@/shared/lib/use-title'

interface PageHeaderProps {
  title: string
  children?: ReactNode
}

export function PageHeader({ title, children }: PageHeaderProps) {
  useTitle(title)
  return (
    <div className="mb-5 grid gap-1">
      <h1 className="text-2xl font-bold break-words">{title}</h1>
      {children && <p className="max-w-prose text-muted-foreground">{children}</p>}
    </div>
  )
}
