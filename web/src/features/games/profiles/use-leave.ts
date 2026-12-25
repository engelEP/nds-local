import { useNavigate } from 'react-router'
import { paths } from '@/shared/lib/paths'

/** Leaves a page whose subject was deleted, for the game's profiles, and then forgets it. */
export function useLeaveToProfiles(gameId: string, drop: () => void) {
  const navigate = useNavigate()
  // Replacing: Back must not lead to what no longer exists.
  return async () => {
    await navigate(paths.gameProfiles(gameId), { replace: true })
    drop()
  }
}
