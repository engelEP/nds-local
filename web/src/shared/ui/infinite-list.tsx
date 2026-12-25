import { LoaderCircle } from 'lucide-react'
import { useEffect, useRef, type Key, type ReactNode } from 'react'
import { formatNumber } from '@/shared/lib/format'
import { Button } from './button'
import { Failure } from './query-state'

/** How far before the end of the list the next items are asked for. */
const AHEAD = '0px 0px 200px 0px'

interface InfiniteListProps<T> {
  items: T[]
  total: number
  getKey: (item: T) => Key
  renderItem: (item: T) => ReactNode
  hasMore: boolean
  loading: boolean
  /** Something else is being fetched: wait for it before asking for more. */
  paused?: boolean
  /** Why the last "load more" failed. */
  error?: unknown
  onLoadMore: () => Promise<unknown>
}

/** A list that grows as its end comes near, and also from a button. */
export function InfiniteList<T>({
  items,
  total,
  getKey,
  renderItem,
  hasMore,
  loading,
  paused = false,
  error,
  onLoadMore,
}: InfiniteListProps<T>) {
  const sentinel = useRef<HTMLDivElement>(null)
  const count = useRef<HTMLParagraphElement>(null)
  const asking = useRef(false)
  const pressed = useRef(false)
  const failed = Boolean(error)
  const waiting = loading || paused

  function load() {
    if (asking.current || waiting || !hasMore) return
    asking.current = true
    void onLoadMore().finally(() => {
      asking.current = false
    })
  }

  const latest = useRef(load)
  useEffect(() => {
    latest.current = load
  })

  // A new observer after each load reports again if the end is still near.
  // After a failure there is none: only the reader retries.
  useEffect(() => {
    const end = sentinel.current
    if (!end || !hasMore || waiting || failed || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(
      (entries) => entries.some((entry) => entry.isIntersecting) && latest.current(),
      { rootMargin: AHEAD },
    )
    observer.observe(end)
    return () => observer.disconnect()
  }, [hasMore, waiting, failed, items.length])

  // The button leaves with the last items; the focus must not fall to the top of the page.
  useEffect(() => {
    if (hasMore || !pressed.current) return
    pressed.current = false
    if (document.activeElement === document.body) count.current?.focus({ preventScroll: true })
  }, [hasMore])

  return (
    <div className="grid gap-4">
      <ul className="grid gap-4">
        {items.map((item) => (
          <li key={getKey(item)} className="min-w-0">
            {renderItem(item)}
          </li>
        ))}
      </ul>
      {loading && (
        <p className="flex items-center justify-center gap-2 text-sm text-muted-foreground">
          <LoaderCircle className="size-4 animate-spin" aria-hidden />
          Cargando más…
        </p>
      )}
      {failed && <Failure error={error} retrying={waiting} onRetry={load} />}
      <div ref={sentinel} aria-hidden />
      <div className="grid justify-items-center gap-2">
        {hasMore && !failed && (
          <Button
            variant="outline"
            aria-disabled={waiting || undefined}
            onBlur={(event) => {
              if (event.relatedTarget) pressed.current = false
            }}
            onClick={() => {
              pressed.current = true
              load()
            }}
          >
            Cargar más
          </Button>
        )}
        <p ref={count} tabIndex={-1} role="status" className="text-sm text-muted-foreground">
          {formatNumber(items.length)} de {formatNumber(total)}
        </p>
      </div>
    </div>
  )
}
