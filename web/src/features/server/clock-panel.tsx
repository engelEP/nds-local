import { useRef, useState, type FormEvent, type RefObject } from 'react'
import { errorMessage } from '@/shared/api/client'
import { useSetClock, useTickingClock } from '@/shared/api/clock'
import { shownInForm, succeed } from '@/shared/lib/feedback'
import { formatDuration, formatUtcSeconds } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { FieldForm } from '@/shared/ui/field-form'
import { Panel } from '@/shared/ui/panel'
import { QueryState } from '@/shared/ui/query-state'
import { ResetClockButton } from '@/shared/ui/reset-clock-button'
import { Stat } from '@/shared/ui/stat'

const MIN = '2000-01-01T00:00'
const MAX = '2099-12-31T23:59'
const FOUR_DIGIT_YEAR = /^\d{4}-/

function offsetInWords(seconds: number) {
  if (seconds === 0) return 'En hora real'
  return `${formatDuration(seconds)} ${seconds > 0 ? 'por delante' : 'por detrás'} de la hora real`
}

function SetClockForm({ offset, returnFocus }: { offset: number; returnFocus: RefObject<HTMLElement | null> }) {
  const [value, setValue] = useState('')
  const [error, setError] = useState<string>()
  const set = useSetClock()

  function submit(event: FormEvent) {
    event.preventDefault()
    // The input has no time zone; what is typed is read as UTC.
    const minutes = value.slice(0, 16)
    if (!value) return setError('Escribe fecha y hora.')
    // As text, a longer year would sort inside the range.
    if (!FOUR_DIGIT_YEAR.test(value) || minutes < MIN || minutes > MAX) return setError('Entre el año 2000 y el 2099.')
    setError(undefined)
    const time = `${value.length === 16 ? `${value}:00` : value.slice(0, 19)}Z`
    succeed(set.mutateAsync(time), 'Reloj del servidor cambiado').then(() => setValue(''), shownInForm)
  }

  return (
    <div className="grid gap-3">
      <FieldForm
        onSubmit={submit}
        noValidate
        className="basis-60"
        label="Nueva fecha y hora (UTC)"
        type="datetime-local"
        min={MIN}
        max={MAX}
        value={value}
        error={error ?? (set.error ? errorMessage(set.error) : undefined)}
        hint="Cambia la fecha que reciben todas las consolas: la tienda de Fire Emblem y la semana de Dragon Quest IX."
        onChange={(event) => {
          setValue(event.target.value)
          setError(undefined)
          set.reset()
        }}
        action={
          <Button type="submit" pending={set.isPending}>
            Cambiar el reloj
          </Button>
        }
      />
      <ResetClockButton className="justify-self-start" disabled={offset === 0} returnFocus={returnFocus} />
    </div>
  )
}

export function ClockPanel() {
  const { query, times } = useTickingClock()
  const title = useRef<HTMLHeadingElement>(null)
  return (
    <Panel title="Reloj" titleRef={title}>
      <QueryState query={query}>
        {() =>
          times && (
            <div className="grid gap-4">
              <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-1">
                <Stat label="Hora del servidor (UTC)" value={formatUtcSeconds(times.server)} className="text-xl font-bold" />
                <Stat label="Hora real (UTC)" value={formatUtcSeconds(times.real)} className="text-xl" />
              </dl>
              <p className="font-semibold">{offsetInWords(times.offsetSeconds)}</p>
              <SetClockForm offset={times.offsetSeconds} returnFocus={title} />
            </div>
          )
        }
      </QueryState>
    </Panel>
  )
}
