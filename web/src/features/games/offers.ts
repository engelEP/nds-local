import { formatList } from '@/shared/lib/format'
import { OTHER_GAME_ID, type Game } from './api'

const OFFERS = [
  { flag: 'has_downloads', name: 'contenido descargable' },
  { flag: 'has_records', name: 'registros en línea' },
  { flag: 'has_friends', name: 'lista de amigos' },
] as const

/** One line about what the server does for a game. */
export function offerSentence(game: Game) {
  if (game.id === OTHER_GAME_ID) return 'El servidor no conoce estos juegos, pero guarda sus perfiles.'
  const names = OFFERS.filter(({ flag }) => game[flag]).map(({ name }) => name)
  if (names.length === 0) return 'Solo conexión.'
  const list = formatList(names)
  return `${list.charAt(0).toUpperCase()}${list.slice(1)}.`
}
