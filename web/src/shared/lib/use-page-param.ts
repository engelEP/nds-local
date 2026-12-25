import { useCallback, useEffect } from 'react'
import { useSearchParams } from 'react-router'

const NAME = 'pagina'

/** The page number kept in the address (`?pagina=2`). Anything else there means the first one. */
export function usePageParam() {
  const [params, setParams] = useSearchParams()
  const raw = params.get(NAME) ?? ''
  const page = /^[1-9]\d{0,5}$/.test(raw) ? Number(raw) : 1
  const setPage = useCallback(
    (next: number, { replace = false } = {}) =>
      setParams(
        (current) => {
          const changed = new URLSearchParams(current)
          if (next > 1) changed.set(NAME, String(next))
          else changed.delete(NAME)
          return changed
        },
        // The reader stays where they are.
        { replace, preventScrollReset: true },
      ),
    [setParams],
  )
  return [page, setPage] as const
}

/** Goes to the last page when the address asks for one past it. */
export function useClampPage(page: number, pages: number | undefined, setPage: ReturnType<typeof usePageParam>[1]) {
  useEffect(() => {
    if (pages && page > pages) setPage(pages, { replace: true })
  }, [page, pages, setPage])
}
