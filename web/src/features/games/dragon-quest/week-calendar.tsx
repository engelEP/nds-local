import { useRef, type RefObject } from 'react'
import { useSetClock } from '@/shared/api/clock'
import { succeed } from '@/shared/lib/feedback'
import { formatUtcDateTime, formatUtcDay } from '@/shared/lib/format'
import { useClampPage, usePageParam } from '@/shared/lib/use-page-param'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { Pagination } from '@/shared/ui/pagination'
import { Panel } from '@/shared/ui/panel'
import { QueryState } from '@/shared/ui/query-state'
import { ScrollArea } from '@/shared/ui/scroll-area'
import { useWeekPage, WEEKS_PER_PAGE, type Week } from './api'

// What is left of the screen, so that the pages below the list are always in sight.
// From `lg` the subtracted part is everything else on the page; before, only the rest of the panel.
const LIST_HEIGHT = 'max-h-[max(16rem,calc(100dvh-16rem))] lg:max-h-[max(13rem,calc(100dvh-31.5rem))]'

interface MoveToProps {
  week: Week
  onMoved: () => void
  returnFocus: RefObject<HTMLElement | null>
}

function MoveTo({ week, onMoved, returnFocus }: MoveToProps) {
  const setClock = useSetClock()
  return (
    <ConfirmDialog
      trigger={
        <Button variant="outline" aria-label={`Ir a la semana ${week.name}, ${formatUtcDay(week.starts_at)}`}>
          Ir a esta
        </Button>
      }
      title="Cambiar de semana"
      description={
        <>
          <p>
            El reloj del servidor pasará al {formatUtcDateTime(week.starts_at)} (UTC), inicio de{' '}
            <span lang="en">{week.name}</span>.
          </p>
          <p>Esto también cambia la tienda de Fire Emblem.</p>
        </>
      }
      confirmLabel="Cambiar el reloj"
      returnFocus={returnFocus}
      onConfirm={async () => {
        await succeed(setClock.mutateAsync(week.starts_at), 'Reloj del servidor cambiado')
        onMoved()
      }}
    />
  )
}

export function WeekCalendar({ current }: { current: Week | undefined }) {
  const [page, setPage] = usePageParam()
  const { query: weeks, known } = useWeekPage(page)
  const title = useRef<HTMLHeadingElement>(null)
  useClampPage(page, weeks.isPlaceholderData ? undefined : weeks.data?.pages, setPage)

  return (
    <Panel title="Calendario de 52 semanas" titleRef={title}>
      <p className="mb-2 text-sm text-muted-foreground">Desde la semana en curso. Fechas en UTC.</p>
      <div className="grid gap-4">
        <div>
          <QueryState query={weeks}>
            {(data) => (
              <ScrollArea label="Semanas" resetKey={data.items[0]?.starts_at} className={LIST_HEIGHT}>
                <ol
                  start={(data.page - 1) * data.page_size + 1}
                  aria-busy={weeks.isPlaceholderData || undefined}
                  className="divide-y divide-frame aria-busy:opacity-60"
                >
                  {data.items.map((week) => {
                    const isCurrent = week.starts_at === current?.starts_at
                    return (
                      <li
                        key={week.starts_at}
                        aria-current={isCurrent ? 'date' : undefined}
                        className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 py-2 md:grid-cols-[minmax(0,1fr)_17rem_6.5rem]"
                      >
                        <span lang="en" className="font-semibold break-words">
                          {week.name}
                        </span>
                        <span className="row-start-2 text-sm text-muted-foreground md:row-start-auto">
                          {formatUtcDay(week.starts_at)} – {formatUtcDay(week.ends_at)}
                        </span>
                        <span className="row-span-2 justify-self-end md:row-span-1">
                          {isCurrent ? (
                            <Badge>En curso</Badge>
                          ) : (
                            // The chosen week becomes the first of the first page.
                            <MoveTo week={week} onMoved={() => setPage(1)} returnFocus={title} />
                          )}
                        </span>
                      </li>
                    )
                  })}
                </ol>
              </ScrollArea>
            )}
          </QueryState>
        </div>
        {/* Outside, with the last known totals: a page that fails still leaves the way back. */}
        {known && (
          <Pagination
            label="Páginas del calendario"
            page={page}
            pages={known.pages}
            pageSize={WEEKS_PER_PAGE}
            total={known.total}
            onPageChange={setPage}
          />
        )}
      </div>
    </Panel>
  )
}
