import type { ProfileFields } from './api'

export const LABEL_MAX = 40

const FIELD_MAX: Record<keyof ProfileFields, number> = {
  uniquenick: 64,
  nick: 32,
  firstname: 32,
  lastname: 32,
}

export function fieldError(field: keyof ProfileFields, value: string) {
  if (value.length > FIELD_MAX[field]) return `Máximo ${FIELD_MAX[field]} caracteres.`
  // Printable ASCII without the backslash, which separates fields in the console's protocol.
  if (!/^[ -[\]-~]*$/.test(value)) return 'Sin tildes, eñes, emojis ni la barra \\.'
  return undefined
}
