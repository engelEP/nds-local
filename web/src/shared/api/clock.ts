// The server clock is read and moved by both the server page and the Dragon Quest page,
// and features do not import each other, so it lives here.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNow } from '@/shared/lib/use-now'
import { api } from './client'
import { queryKeys } from './query-keys'

export interface Clock {
  server_time: string
  real_time: string
  offset_seconds: number
}

const CLOCK_PATH = '/server/clock'
const CLOCK_REFRESH_MS = 30_000

function useClock() {
  return useQuery({
    queryKey: queryKeys.clock,
    queryFn: () => api<Clock>(CLOCK_PATH),
    refetchInterval: CLOCK_REFRESH_MS,
  })
}

/** Server and real time, ticking from the last answer. */
export function useTickingClock() {
  const query = useClock()
  const now = useNow()
  const elapsed = Math.max(0, now - query.dataUpdatedAt)
  const times = query.data && {
    server: Date.parse(query.data.server_time) + elapsed,
    real: Date.parse(query.data.real_time) + elapsed,
    offsetSeconds: query.data.offset_seconds,
  }
  return { query, times }
}

function useClockMutation<T>(mutationFn: (variables: T) => Promise<Clock>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: async (clock) => {
      await client.cancelQueries({ queryKey: queryKeys.clock })
      client.setQueryData(queryKeys.clock, clock)
      // Weeks that are not on screen belong to the old date: better none than those.
      client.removeQueries({ queryKey: queryKeys.weeks.all, type: 'inactive' })
      // The week and the server summary depend on the date.
      void client.invalidateQueries({ predicate: (query) => query.queryKey[0] !== queryKeys.clock[0] })
    },
  })
}

export function useSetClock() {
  return useClockMutation((serverTime: string) =>
    api<Clock>(CLOCK_PATH, 'PUT', { server_time: serverTime }),
  )
}

export function useResetClock() {
  return useClockMutation<undefined>(() => api<Clock>(CLOCK_PATH, 'DELETE'))
}
