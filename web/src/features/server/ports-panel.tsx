import { Panel } from '@/shared/ui/panel'
import type { ServerStatus } from './api'
import { StateIndicator } from './state-indicator'

const PORT_NAMES: Record<string, string> = {
  dns: 'DNS',
  http: 'HTTP',
  ssl: 'SSL (cuenta)',
  presence: 'Presencia',
  search: 'Búsqueda',
  available: 'Disponibilidad',
  gamestats: 'Estadísticas',
  admin: 'Este panel',
}

export function PortsPanel({ ports, stale }: { ports: ServerStatus['ports']; stale: boolean }) {
  return (
    <Panel title="Puertos">
      <table className="w-full text-left text-sm">
        <thead className="text-muted-foreground">
          <tr className="border-b border-frame">
            <th scope="col" className="py-1.5 font-semibold">Servicio</th>
            <th scope="col" className="py-1.5 font-semibold">Puerto</th>
            <th scope="col" className="py-1.5 text-right font-semibold">Estado</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-frame">
          {ports.map((port) => (
            <tr key={`${port.name}-${port.protocol}-${port.port}`}>
              <th scope="row" className="py-1.5 pr-2 font-semibold">{PORT_NAMES[port.name] ?? port.name}</th>
              <td className="py-1.5 font-mono">
                {port.protocol.toUpperCase()} {port.port}
              </td>
              <td className="py-1.5 text-right">
                <StateIndicator ok={stale ? undefined : port.open} yes="Abierto" no="Cerrado" />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  )
}
