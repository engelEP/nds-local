import { Trash2 } from 'lucide-react'
import { Link } from 'react-router'
import { succeed } from '@/shared/lib/feedback'
import { compareText, count } from '@/shared/lib/format'
import { paths } from '@/shared/lib/paths'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { Panel } from '@/shared/ui/panel'
import { QueryState } from '@/shared/ui/query-state'
import {
  consoleName,
  gameIdOf,
  gameName,
  profileName,
  useAccount,
  useDeleteAccount,
  type Account,
  type Profile,
} from './api'
import { LabelEditor } from './label-editor'
import { useLeaveToProfiles } from './use-leave'

const byGame = (profiles: Profile[]) => [...profiles].sort((a, b) => compareText(gameName(a), gameName(b)))

function DeleteConsole({ account, gameId }: { account: Account; gameId: string }) {
  const { remove, unlist, drop } = useDeleteAccount(account)
  const leave = useLeaveToProfiles(gameId, drop)
  const name = consoleName(account)
  const records = account.profiles.reduce((sum, profile) => sum + profile.record_count, 0)
  const friends = account.profiles.reduce((sum, profile) => sum + profile.friend_count, 0)
  return (
    <ConfirmDialog
      destructive
      trigger={
        <Button variant="outline" className="justify-self-start text-destructive">
          <Trash2 aria-hidden />
          Borrar consola
        </Button>
      }
      title={`Borrar ${name}`}
      description={
        <>
          <p>
            Se pierden {count.profiles(account.profiles.length)}, {count.records(records)} y {count.friends(friends)}, de
            todos sus juegos:
          </p>
          <ul className="list-disc pl-5">
            {byGame(account.profiles).map((profile) => (
              <li key={profile.profileid}>
                {gameName(profile)}: {profileName(profile)}
              </li>
            ))}
          </ul>
          <p>No se puede deshacer.</p>
        </>
      }
      confirmLabel="Borrar definitivamente"
      onConfirm={async () => {
        await succeed(remove.mutateAsync(), 'Consola borrada')
        await leave()
      }}
      onGone={async () => {
        await unlist()
        await leave()
      }}
    />
  )
}

function OtherProfiles({ profiles }: { profiles: Profile[] }) {
  if (profiles.length === 0) return <p className="text-muted-foreground">No tiene más perfiles.</p>
  return (
    <div>
      <h3 className="text-sm text-muted-foreground">Sus otros perfiles</h3>
      <ul className="divide-y divide-frame">
        {byGame(profiles).map((other) => (
          <li key={other.profileid}>
            <Link
              to={paths.profile(gameIdOf(other), other.profileid)}
              className="flex min-h-11 flex-wrap items-center gap-x-2 py-1 font-bold break-all text-primary-text underline underline-offset-4"
            >
              {profileName(other)}{' '}
              <span className="text-sm font-normal text-muted-foreground">{gameName(other)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** The console a profile belongs to, and what it has in other games. */
export function ConsolePanel({ profile }: { profile: Profile }) {
  const account = useAccount(profile.userid)
  return (
    <Panel title="Consola">
      <QueryState query={account}>
        {(data) => (
          <div className="grid gap-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-lg font-bold break-words">{consoleName(data)}</p>
              {!data.is_sample && <LabelEditor account={data} />}
            </div>
            <OtherProfiles profiles={data.profiles.filter(({ profileid }) => profileid !== profile.profileid)} />
            {!data.is_sample && <DeleteConsole account={data} gameId={gameIdOf(profile)} />}
          </div>
        )}
      </QueryState>
    </Panel>
  )
}
