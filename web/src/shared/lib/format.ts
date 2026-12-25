const LOCALE = 'es-ES'

const dateTime = new Intl.DateTimeFormat(LOCALE, { dateStyle: 'medium', timeStyle: 'short' })
const utcDateTime = new Intl.DateTimeFormat(LOCALE, {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'UTC',
})
const utcSeconds = new Intl.DateTimeFormat(LOCALE, {
  dateStyle: 'medium',
  timeStyle: 'medium',
  timeZone: 'UTC',
})
const utcDay = new Intl.DateTimeFormat(LOCALE, {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
})

const number = new Intl.NumberFormat(LOCALE)
const collator = new Intl.Collator(LOCALE)
const list = new Intl.ListFormat(LOCALE)

/** In the browser's time zone. */
export const formatDateTime = (iso: string) => dateTime.format(new Date(iso))
export const formatUtcDateTime = (value: string | number) => utcDateTime.format(new Date(value))
export const formatUtcSeconds = (value: string | number) => utcSeconds.format(new Date(value))
export const formatUtcDay = (iso: string) => utcDay.format(new Date(iso))
export const formatNumber = (value: number) => number.format(value)

export const compareText = (a: string, b: string) => collator.compare(a, b)
/** "a, b y c". */
export const formatList = (items: string[]) => list.format(items)

function plural(amount: number, one: string, many: string) {
  return `${formatNumber(amount)} ${amount === 1 ? one : many}`
}

/** The things that are counted in more than one place. */
export const count = {
  profiles: (amount: number) => plural(amount, 'perfil', 'perfiles'),
  records: (amount: number) => plural(amount, 'registro', 'registros'),
  friends: (amount: number) => plural(amount, 'amigo', 'amigos'),
}

export function formatFriendCode(code: string) {
  return code.replace(/(\d{4})(?=\d)/g, '$1 ')
}

/** The two largest units of a span: "2 días y 3 horas". */
export function formatDuration(seconds: number) {
  const total = Math.floor(Math.abs(seconds))
  const units = [
    [Math.floor(total / 86400), 'día', 'días'],
    [Math.floor((total % 86400) / 3600), 'hora', 'horas'],
    [Math.floor((total % 3600) / 60), 'minuto', 'minutos'],
    [total % 60, 'segundo', 'segundos'],
  ] as const
  const first = units.findIndex(([value]) => value > 0)
  if (first === -1) return '0 segundos'
  return units
    .slice(first, first + 2)
    .filter(([value]) => value > 0)
    .map(([value, one, many]) => plural(value, one, many))
    .join(' y ')
}
