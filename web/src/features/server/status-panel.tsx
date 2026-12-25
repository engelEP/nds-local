import { formatDateTime, formatNumber } from '@/shared/lib/format'
import { Panel } from '@/shared/ui/panel'
import { Stat } from '@/shared/ui/stat'
import type { ServerStatus } from './api'
import { StateIndicator } from './state-indicator'

/** `stale`: the server has stopped answering, so `server` is only what it said last. */
export function StatusPanel({ server, stale }: { server: ServerStatus; stale: boolean }) {
  const counts = [
    ['Consolas', server.counts.accounts],
    ['Perfiles', server.counts.profiles],
    ['Registros', server.counts.records],
    ['Amigos', server.counts.friends],
  ] as const
  return (
    <Panel title="Estado">
      <p>
        <StateIndicator ok={stale ? undefined : true} yes="En marcha" />
        {!stale && <> desde el {formatDateTime(server.started_at)}</>}
      </p>
      <p className="mt-1">
        Acceso SSL: <StateIndicator ok={stale ? undefined : server.ssl_running} yes="activo" no="parado" />
      </p>
      <p className="mt-1 text-sm text-muted-foreground">Escucha en {server.bind_host}</p>
      <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-frame pt-3 sm:grid-cols-4">
        {counts.map(([label, value]) => (
          <Stat key={label} label={label} value={formatNumber(value)} className="text-2xl font-bold" />
        ))}
      </dl>
    </Panel>
  )
}
