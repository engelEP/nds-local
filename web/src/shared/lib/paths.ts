/** Every address of the panel: patterns for the router, builders for links. */
export const routePatterns = {
  home: '/',
  games: '/juegos',
  game: '/juegos/:gameId',
  gameTab: '/juegos/:gameId/:tab',
  profile: '/juegos/:gameId/perfiles/:profileid',
  server: '/servidor',
} as const

/** The tab that every game has. */
export const PROFILES_TAB = 'perfiles'

const game = (gameId: string) => `${routePatterns.games}/${encodeURIComponent(gameId)}`
const gameTab = (gameId: string, tab: string) => `${game(gameId)}/${encodeURIComponent(tab)}`

export const paths = {
  games: routePatterns.games,
  game,
  gameTab,
  gameProfiles: (gameId: string) => gameTab(gameId, PROFILES_TAB),
  profile: (gameId: string, profileid: string) =>
    `${gameTab(gameId, PROFILES_TAB)}/${encodeURIComponent(profileid)}`,
  server: routePatterns.server,
}
