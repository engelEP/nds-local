import { useRef, type RefObject } from 'react'
import { useTickingClock } from '@/shared/api/clock'
import { formatDuration, formatUtcDateTime } from '@/shared/lib/format'
import { Panel } from '@/shared/ui/panel'
import { QueryState } from '@/shared/ui/query-state'
import { ResetClockButton } from '@/shared/ui/reset-clock-button'
import { useCurrentWeek, useRefreshWeeksWhenOver, type Week } from './api'
import { WeekCalendar } from './week-calendar'

function OffsetNotice({ returnFocus }: { returnFocus: RefObject<HTMLElement | null> }) {
  const { times } = useTickingClock()
  if (!times || times.offsetSeconds === 0) return null
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border-2 border-primary bg-card p-3">
      <p className="min-w-0 flex-1 basis-60">
        <strong>El reloj del servidor está cambiado.</strong> Marca {formatUtcDateTime(times.server)} (UTC).
      </p>
      <ResetClockButton returnFocus={returnFocus} />
    </div>
  )
}

function CurrentWeek({ week, titleRef }: { week: Week; titleRef: RefObject<HTMLHeadingElement | null> }) {
  const { times } = useTickingClock()
  const left = times && (Date.parse(week.ends_at) - times.server) / 1000
  useRefreshWeeksWhenOver(left !== undefined && left <= 0, week.ends_at)
  return (
    <Panel title="Semana en curso" titleRef={titleRef}>
      <p lang="en" className="text-3xl font-bold break-words text-primary-text sm:text-4xl">
        {week.name}
      </p>
      <p className="mt-2">
        Del {formatUtcDateTime(week.starts_at)} al {formatUtcDateTime(week.ends_at)} (UTC)
      </p>
      {left !== undefined && left > 0 && (
        <p className="mt-1 font-mono text-sm text-muted-foreground">Quedan {formatDuration(left)}</p>
      )}
    </Panel>
  )
}

export function DragonQuestPanel() {
  const current = useCurrentWeek()
  const title = useRef<HTMLHeadingElement>(null)
  return (
    <div className="grid items-start gap-4 lg:grid-cols-[17rem_minmax(0,1fr)]">
      <div className="grid gap-4">
        <p className="text-muted-foreground">La semana decide qué vende la tienda DQVC.</p>
        <QueryState query={current}>{(week) => <CurrentWeek week={week} titleRef={title} />}</QueryState>
        <OffsetNotice returnFocus={title} />
      </div>
      <WeekCalendar current={current.data} />
    </div>
  )
}
