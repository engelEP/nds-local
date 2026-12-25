import { Link } from 'react-router'
import { count, formatDateTime } from '@/shared/lib/format'
import { paths } from '@/shared/lib/paths'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Panel } from '@/shared/ui/panel'
import { consoleName, gameIdOf, profileName, type Profile } from './api'
import { FriendCode } from './friend-code'

export function ProfileCard({ profile }: { profile: Profile }) {
  const nick = profileName(profile)
  const owner = consoleName({ label: profile.account_label, userid: profile.userid })
  return (
    <Panel
      title={
        <>
          <span className="min-w-0 break-all">{nick}</span>
          {profile.is_sample && <Badge>Ejemplo</Badge>}
        </>
      }
      actions={
        <Button asChild variant="outline">
          <Link to={paths.profile(gameIdOf(profile), profile.profileid)} aria-label={`Ver perfil ${nick}, ${owner}`}>
            Ver perfil
          </Link>
        </Button>
      }
    >
      <div className="grid gap-x-4 gap-y-2 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
        <div className="min-w-0 break-words">
          {profile.uniquenick && profile.uniquenick !== nick && <p>Nick en línea: {profile.uniquenick}</p>}
          {/* Only for the games the server does not know, which share one list. */}
          {!profile.game_id && <p>Código de juego: {profile.gamecd}</p>}
          <p>{owner}</p>
          <p className="text-sm text-muted-foreground">
            {profile.has_friend_list && <>{count.friends(profile.friend_count)} · </>}
            {count.records(profile.record_count)} · cambiado el {formatDateTime(profile.updated_at)}
          </p>
        </div>
        {profile.friend_code && <FriendCode code={profile.friend_code} of={`${nick}, ${owner}`} />}
      </div>
    </Panel>
  )
}
