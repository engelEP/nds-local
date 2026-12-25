import { useQuery } from '@tanstack/react-query'
import type { Clock } from '@/shared/api/clock'
import { api } from '@/shared/api/client'
import { queryKeys } from '@/shared/api/query-keys'

interface Port {
  name: 'dns' | 'http' | 'ssl' | 'presence' | 'search' | 'available' | 'gamestats' | 'admin'
  protocol: 'udp' | 'tcp'
  port: number
  open: boolean
}

export interface ServerStatus {
  started_at: string
  answer_ip: string
  bind_host: string
  ssl_running: boolean
  ports: Port[]
  counts: { accounts: number; profiles: number; records: number; friends: number }
  clock: Clock
}

const SERVER_PATH = '/server'
const SERVER_REFRESH_MS = 15_000

export function useServerStatus() {
  return useQuery({
    queryKey: queryKeys.server,
    queryFn: () => api<ServerStatus>(SERVER_PATH),
    refetchInterval: SERVER_REFRESH_MS,
  })
}
