import { UserMinus } from 'lucide-react'
import { useRef, type RefObject } from 'react'
import { announce } from '@/shared/lib/feedback'
import { rescueFocus } from '@/shared/lib/focus'
import { Button } from '@/shared/ui/button'
import { Panel } from '@/shared/ui/panel'
import { QueryState } from '@/shared/ui/query-state'
import { AddFriend } from './add-friend'
import { useFriends, useRemoveFriend, type Friend, type Profile } from './api'
import { FriendCode } from './friend-code'

interface FriendRowProps {
  profileid: string
  friend: Friend
  readOnly: boolean
  /** Where the focus goes once the row is gone. */
  returnFocus: RefObject<HTMLElement | null>
}

function FriendRow({ profileid, friend, readOnly, returnFocus }: FriendRowProps) {
  const remove = useRemoveFriend(profileid)
  const name = friend.known ? friend.uniquenick || 'Sin nick' : 'Sin perfil en este servidor'
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
      <div className="min-w-0 flex-1 basis-48">
        <p className={friend.known ? 'font-bold break-words' : 'text-muted-foreground'}>{name}</p>
        <p className="text-sm break-words text-muted-foreground">
          {friend.account_label && <>{friend.account_label} · </>}id {friend.profileid}
        </p>
      </div>
      {friend.friend_code && <FriendCode code={friend.friend_code} of={name} />}
      {!readOnly && (
        <Button
          variant="outline"
          aria-label={`Quitar al amigo ${friend.known ? name : friend.profileid}`}
          pending={remove.isPending}
          onClick={(event) => {
            const button = event.currentTarget
            void announce(remove.mutateAsync(friend.profileid), 'Amigo quitado').then(() =>
              rescueFocus(returnFocus, button),
            )
          }}
        >
          <UserMinus aria-hidden />
          Quitar
        </Button>
      )}
    </li>
  )
}

export function FriendsSection({ profile }: { profile: Profile }) {
  const friends = useFriends(profile.profileid)
  const title = useRef<HTMLHeadingElement>(null)
  return (
    <Panel title="Amigos" titleRef={title}>
      {!profile.is_sample && <AddFriend profileid={profile.profileid} />}
      <QueryState query={friends}>
        {(data) =>
          data.length === 0 ? (
            <p className="text-muted-foreground">Sin amigos.</p>
          ) : (
            <ul className="divide-y divide-frame">
              {data.map((friend) => (
                <FriendRow
                  key={friend.profileid}
                  profileid={profile.profileid}
                  friend={friend}
                  readOnly={profile.is_sample}
                  returnFocus={title}
                />
              ))}
            </ul>
          )
        }
      </QueryState>
    </Panel>
  )
}
