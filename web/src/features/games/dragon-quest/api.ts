import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { api } from '@/shared/api/client'
import { usePage, type Page } from '@/shared/api/paging'
import { queryKeys } from '@/shared/api/query-keys'

export interface Week {
  index: number
  name: string
  starts_at: string
  ends_at: string
}

export const WEEKS_PER_PAGE = 20

const WEEKS_REFRESH_MS = 60_000

const WEEKS = '/dragon-quest/weeks'
const CURRENT_WEEK = `${WEEKS}/current`
const weekPagePath = (page: number) => `${WEEKS}?page=${page}&page_size=${WEEKS_PER_PAGE}`

export function useCurrentWeek() {
  return useQuery({
    queryKey: queryKeys.weeks.current,
    queryFn: () => api<Week>(CURRENT_WEEK),
    refetchInterval: WEEKS_REFRESH_MS,
  })
}

export function useWeekPage(page: number) {
  return usePage<Week>(queryKeys.weeks.pages, page, (wanted) => api<Page<Week>>(weekPagePath(wanted)), {
    refetchInterval: WEEKS_REFRESH_MS,
  })
}

/** Asks for the weeks again as soon as the one ending at `endsAt` is over, once. */
export function useRefreshWeeksWhenOver(over: boolean, endsAt: string) {
  const client = useQueryClient()
  // A server that still answers the old week is left to the usual refresh.
  const asked = useRef<string>(undefined)
  useEffect(() => {
    if (!over || asked.current === endsAt) return
    asked.current = endsAt
    void client.invalidateQueries({ queryKey: queryKeys.weeks.all })
  }, [over, endsAt, client])
}
