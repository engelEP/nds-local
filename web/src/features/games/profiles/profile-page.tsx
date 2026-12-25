import { Trash2 } from 'lucide-react'
import { Navigate, useParams } from 'react-router'
import { succeed } from '@/shared/lib/feedback'
import { count, formatDateTime } from '@/shared/lib/format'
import { paths } from '@/shared/lib/paths'
import { BackLink } from '@/shared/ui/back-link'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { PageHeader } from '@/shared/ui/page-header'
import { Panel } from '@/shared/ui/panel'
import { QueryState } from '@/shared/ui/query-state'
import { gameIdOf, gameName, profileName, useDeleteProfile, useProfile, type Profile } from './api'
import { ConsolePanel } from './console-panel'
import { FriendCode } from './friend-code'
import { FriendsSection } from './friends-section'
import { ProfileForm } from './profile-form'
import { useLeaveToProfiles } from './use-leave'

function DeleteProfile({ profile }: { profile: Profile }) {
  const { remove, unlist, drop } = useDeleteProfile(profile)
  const leave = useLeaveToProfiles(gameIdOf(profile), drop)
  const name = profileName(profile)
  return (
    <ConfirmDialog
      destructive
      trigger={
        <Button variant="outline" className="justify-self-start text-destructive">
          <Trash2 aria-hidden />
          Borrar perfil
        </Button>
      }
      title={`Borrar el perfil ${name}`}
      description={
        <p>
          Se pierden {count.records(profile.record_count)}
          {profile.has_friend_list && <> y {count.friends(profile.friend_count)}</>} de{' '}
          {gameName(profile)}. No se puede deshacer.
        </p>
      }
      confirmLabel="Borrar definitivamente"
      onConfirm={async () => {
        await succeed(remove.mutateAsync(), 'Perfil borrado')
        await leave()
      }}
      onGone={async () => {
        await unlist()
        await leave()
      }}
    />
  )
}

function ProfileDetail({ profile }: { profile: Profile }) {
  const name = profileName(profile)
  return (
    <>
      <PageHeader title={name}>{gameName(profile)}</PageHeader>
      <div className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-1">
        {profile.is_sample && <Badge>Ejemplo</Badge>}
        <FriendCode code={profile.friend_code} of={name} />
        <p className="text-sm text-muted-foreground">
          Id {profile.profileid} · {count.records(profile.record_count)} · cambiado el{' '}
          {formatDateTime(profile.updated_at)}
        </p>
      </div>
      <div className="grid gap-4">
        <Panel title="Datos del perfil">
          <ProfileForm key={profile.profileid} profile={profile} />
        </Panel>
        {profile.has_friend_list && <FriendsSection key={profile.profileid} profile={profile} />}
        {!profile.is_sample && <DeleteProfile profile={profile} />}
        <ConsolePanel key={profile.userid} profile={profile} />
      </div>
    </>
  )
}

export function ProfilePage() {
  const { gameId = '', profileid = '' } = useParams()
  const profile = useProfile(profileid)
  const belongs = profile.data && gameIdOf(profile.data)
  // Opened under another game: to the right address.
  if (belongs && belongs !== gameId) return <Navigate to={paths.profile(belongs, profileid)} replace />
  return (
    <>
      <BackLink to={paths.gameProfiles(gameId)}>Perfiles del juego</BackLink>
      <QueryState query={profile}>{(data) => <ProfileDetail profile={data} />}</QueryState>
    </>
  )
}
