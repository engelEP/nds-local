import { useQuery } from '@tanstack/react-query'
import { api } from '@/shared/api/client'
import { queryKeys } from '@/shared/api/query-keys'

export interface Game {
  id: string
  /** Null for the games the server does not know. */
  title: string | null
  has_downloads: boolean
  has_records: boolean
  has_friends: boolean
  profile_count: number
}

/** Where the profiles of the games the server does not know are kept. */
export const OTHER_GAME_ID = 'other'

export const gameTitle = (game: Pick<Game, 'id' | 'title'>) =>
  game.title ?? (game.id === OTHER_GAME_ID ? 'Otros juegos' : game.id)

const GAMES = '/games'
export const gameApiPath = (id: string) => `${GAMES}/${encodeURIComponent(id)}`

// The counts change from other pages, so they are asked again on every visit.
const staleTime = 0

export function useGames() {
  return useQuery({ queryKey: queryKeys.games, queryFn: () => api<Game[]>(GAMES), staleTime })
}

export function useGame(id: string) {
  return useQuery({
    queryKey: queryKeys.game(id),
    queryFn: () => api<Game>(gameApiPath(id)),
    staleTime,
  })
}
