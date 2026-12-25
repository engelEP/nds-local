// The tabs of each game's page. A new one is a folder here and a line below.
import type { ReactNode } from 'react'
import { PROFILES_TAB } from '@/shared/lib/paths'
import { DragonQuestPanel } from './dragon-quest/dragon-quest-panel'
import { ProfilesTab } from './profiles/profiles-tab'

export interface GameTab {
  slug: string
  label: string
  element: ReactNode
}

/** What a game has besides its profiles. */
const EXTRA_TABS: ReadonlyMap<string, GameTab[]> = new Map([
  ['dq9', [{ slug: 'calendario', label: 'Calendario', element: <DragonQuestPanel /> }]],
])

const PROFILES: GameTab = { slug: PROFILES_TAB, label: 'Perfiles', element: <ProfilesTab /> }

/** In the order they are shown: the first one is where the game opens, the profiles come last. */
export const tabsOf = (gameId: string): GameTab[] => [...(EXTRA_TABS.get(gameId) ?? []), PROFILES]
