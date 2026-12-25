import { CopyButton } from '@/shared/ui/copy-button'
import { PageHeader } from '@/shared/ui/page-header'
import { Panel } from '@/shared/ui/panel'
import { QueryState } from '@/shared/ui/query-state'
import { useServerStatus } from './api'
import { ClockPanel } from './clock-panel'
import { PortsPanel } from './ports-panel'
import { StatusPanel } from './status-panel'

function DnsPanel({ ip }: { ip: string }) {
  return (
    <Panel title="DNS para la consola">
      <p>Escribe esta IP en los dos campos de DNS de la conexión de la consola.</p>
      <p className="mt-2 flex items-center gap-2">
        <span className="font-mono text-2xl font-bold break-all text-primary-text sm:text-3xl">{ip}</span>
        <CopyButton value={ip} label="Copiar la IP" />
      </p>
    </Panel>
  )
}

export function ServerPage() {
  const status = useServerStatus()
  return (
    <>
      <PageHeader title="Servidor">Estado, puertos y reloj del servidor local.</PageHeader>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <div className="grid min-w-0 gap-4">
          <QueryState query={status}>
            {(server) => (
              <div className="grid gap-4">
                <DnsPanel ip={server.answer_ip} />
                <StatusPanel server={server} stale={status.isError} />
                <PortsPanel ports={server.ports} stale={status.isError} />
              </div>
            )}
          </QueryState>
        </div>
        <ClockPanel />
      </div>
    </>
  )
}
