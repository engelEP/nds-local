/** Every key of the query cache. A shorter key covers all the ones that start with it. */
const weeks = ['dq9-weeks'] as const
const accounts = ['account'] as const
const gameProfiles = ['game-profiles'] as const
const profiles = ['profile'] as const
const friends = ['friends'] as const

export const queryKeys = {
  account: (userid: string) => [...accounts, userid] as const,
  gameProfiles: {
    all: gameProfiles,
    of: (gameId: string) => [...gameProfiles, gameId] as const,
  },
  profiles: {
    all: profiles,
    one: (profileid: string) => [...profiles, profileid] as const,
  },
  friends: {
    all: friends,
    of: (profileid: string) => [...friends, profileid] as const,
  },
  games: ['games'] as const,
  game: (gameId: string) => ['games', gameId] as const,
  server: ['server'] as const,
  clock: ['clock'] as const,
  weeks: {
    all: weeks,
    current: [...weeks, 'current'] as const,
    pages: [...weeks, 'page'] as const,
  },
}
