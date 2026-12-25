import { keepPreviousData, useInfiniteQuery, useQuery, type QueryKey } from '@tanstack/react-query'
import { useState } from 'react'

/** A numbered page, as the server sends it. */
export interface Page<T> {
  items: T[]
  page: number
  page_size: number
  total: number
  pages: number
}

/** One piece of a list that is loaded progressively. */
export interface Slice<T> {
  items: T[]
  next_cursor: string | null
  total: number
}

interface PagingOptions {
  refetchInterval?: number
  gcTime?: number
}

/**
 * One numbered page. The one on screen stays until the next one arrives.
 * `known` is the last page that arrived, for what must survive a failed one.
 */
export function usePage<T>(
  key: QueryKey,
  page: number,
  fetchPage: (page: number) => Promise<Page<T>>,
  options?: PagingOptions,
) {
  const query = useQuery({
    queryKey: [...key, page],
    queryFn: () => fetchPage(page),
    placeholderData: keepPreviousData,
    ...options,
  })
  const [known, setKnown] = useState(query.data)
  if (query.data && query.data !== known) setKnown(query.data)
  return { query, known }
}

/** Slices one after another, as one list. `fetchSlice` gets a null cursor for the first one. */
export function useSlices<T>(
  key: QueryKey,
  fetchSlice: (cursor: string | null) => Promise<Slice<T>>,
  options?: PagingOptions,
) {
  const query = useInfiniteQuery({
    queryKey: key,
    queryFn: ({ pageParam }) => fetchSlice(pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    ...options,
  })
  const slices = query.data?.pages
  return {
    /** The list as a whole, for QueryState: a failed "load more" is not a failure of what is shown. */
    query: {
      data: slices && {
        items: slices.flatMap((slice) => slice.items),
        total: slices.at(-1)?.total ?? 0,
      },
      error: query.error,
      isError: query.isError && !query.isFetchNextPageError,
      isFetching: query.isFetching,
      refetch: query.refetch,
    },
    hasMore: query.hasNextPage,
    loadingMore: query.isFetchingNextPage,
    /** Something else is being fetched, so more cannot be asked for yet. */
    refreshing: query.isFetching && !query.isFetchingNextPage,
    moreError: query.isFetchNextPageError ? query.error : null,
    // Never cancels a request in flight to start it again.
    loadMore: () => query.fetchNextPage({ cancelRefetch: false }),
  }
}
