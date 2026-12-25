import { useParams } from 'react-router'
import { InfiniteList } from '@/shared/ui/infinite-list'
import { QueryState } from '@/shared/ui/query-state'
import { useGameProfiles } from './api'
import { ProfileCard } from './profile-card'

/** The profiles of the game in the address. */
export function ProfilesTab() {
  const { gameId = '' } = useParams()
  const profiles = useGameProfiles(gameId)
  const list = profiles.query.data
  // The sample profile does not count: it is there before any console.
  const empty = !profiles.hasMore && list?.items.every((profile) => profile.is_sample)
  return (
    <QueryState query={profiles.query}>
      {({ items, total }) => (
        <div className="grid gap-4">
          {empty && (
            <p className="rounded-lg border-2 border-dashed border-frame p-4">
              Todavía no hay perfiles. Aparecen aquí después de la primera conexión de una consola con este juego.
            </p>
          )}
          <InfiniteList
            items={items}
            total={total}
            getKey={(profile) => profile.profileid}
            renderItem={(profile) => <ProfileCard profile={profile} />}
            hasMore={profiles.hasMore}
            loading={profiles.loadingMore}
            paused={profiles.refreshing}
            error={profiles.moreError}
            onLoadMore={profiles.loadMore}
          />
        </div>
      )}
    </QueryState>
  )
}
