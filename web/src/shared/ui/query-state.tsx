import { TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { errorMessage } from '@/shared/api/client'
import { Button } from './button'

export function Failure({ error, retrying, onRetry }: { error: unknown; retrying: boolean; onRetry: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-lg border-2 border-destructive bg-card p-4">
      <TriangleAlert className="size-5 text-destructive" aria-hidden />
      <p className="min-w-0 flex-1 basis-52 font-semibold">{errorMessage(error)}</p>
      <Button variant="outline" pending={retrying} onClick={onRetry}>
        Reintentar
      </Button>
    </div>
  )
}

function Loading() {
  return (
    <div role="status" className="grid gap-3">
      <span className="sr-only">Cargando…</span>
      {[0, 1, 2].map((row) => (
        <div key={row} className="h-16 animate-pulse rounded-lg bg-muted" />
      ))}
    </div>
  )
}

/** What QueryState needs of a query. */
interface Query<T> {
  data: T | undefined
  error: unknown
  isError: boolean
  isFetching: boolean
  refetch: () => Promise<unknown>
}

/** Loading and failure for one query. Data already shown stays on a failed refresh. */
export function QueryState<T>({ query, children }: { query: Query<T>; children: (data: T) => ReactNode }) {
  const retry = () => void query.refetch()
  if (query.data === undefined) {
    return query.isError ? <Failure error={query.error} retrying={query.isFetching} onRetry={retry} /> : <Loading />
  }
  return (
    <>
      {query.isError && (
        <div className="mb-4">
          <Failure error={query.error} retrying={query.isFetching} onRetry={retry} />
        </div>
      )}
      {children(query.data)}
    </>
  )
}
