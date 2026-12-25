import { useMutation, useQuery, useQueryClient, type InfiniteData, type QueryClient } from '@tanstack/react-query'
import { api, ERROR_CODE, isApiError } from '@/shared/api/client'
import { useSlices, type Slice } from '@/shared/api/paging'
import { queryKeys } from '@/shared/api/query-keys'
import { gameApiPath, OTHER_GAME_ID } from '../api'

export interface Profile {
  profileid: string
  userid: string
  gamecd: string
  game_id: string | null
  game_title: string | null
  /** The label of its console, "" when it has none. */
  account_label: string
  uniquenick: string
  nick: string
  firstname: string
  lastname: string
  friend_code: string | null
  has_friend_list: boolean
  friend_count: number
  record_count: number
  updated_at: string
  is_sample: boolean
}

export interface Account {
  userid: string
  label: string
  created_at: string
  is_sample: boolean
  profiles: Profile[]
}

export interface Friend {
  profileid: string
  known: boolean
  uniquenick: string
  friend_code: string | null
  account_label: string
}

export type ProfileFields = Pick<Profile, 'uniquenick' | 'nick' | 'firstname' | 'lastname'>

export const consoleName = (account: Pick<Account, 'label' | 'userid'>) =>
  account.label || `Consola ${account.userid}`

export const profileName = (profile: Pick<Profile, 'nick' | 'uniquenick'>) =>
  profile.nick || profile.uniquenick || 'Sin apodo'

export const gameName = (profile: Profile) => profile.game_title ?? profile.gamecd

/** Which of the panel's games it belongs to. */
export const gameIdOf = (profile: Profile) => profile.game_id ?? OTHER_GAME_ID

const accountPath = (id: string) => `/accounts/${encodeURIComponent(id)}`
const profilePath = (id: string) => `/profiles/${encodeURIComponent(id)}`
const friendsPath = (id: string) => `${profilePath(id)}/friends`
const friendPath = (id: string, friendId: string) => `${friendsPath(id)}/${encodeURIComponent(friendId)}`

const FIRST_PROFILES = 5
const MORE_PROFILES = 10

const gameProfilesPath = (gameId: string, cursor: string | null) => {
  const path = `${gameApiPath(gameId)}/profiles`
  return cursor === null
    ? `${path}?limit=${FIRST_PROFILES}`
    : `${path}?limit=${MORE_PROFILES}&cursor=${encodeURIComponent(cursor)}`
}

export function useGameProfiles(gameId: string) {
  // Kept for the whole visit, so coming back finds the list as it was left.
  return useSlices(
    queryKeys.gameProfiles.of(gameId),
    (cursor) => api<Slice<Profile>>(gameProfilesPath(gameId, cursor)),
    { gcTime: Infinity },
  )
}

export function useAccount(userid: string) {
  return useQuery({ queryKey: queryKeys.account(userid), queryFn: () => api<Account>(accountPath(userid)) })
}

export function useProfile(id: string) {
  return useQuery({ queryKey: queryKeys.profiles.one(id), queryFn: () => api<Profile>(profilePath(id)) })
}

export function useFriends(id: string) {
  return useQuery({ queryKey: queryKeys.friends.of(id), queryFn: () => api<Friend[]>(friendsPath(id)) })
}

/** Takes what was deleted out of every loaded list at once, then asks the server again. */
async function cutProfiles(client: QueryClient, gone: (profile: Profile) => boolean) {
  const queryKey = queryKeys.gameProfiles.all
  // An answer on its way could still bring it back.
  await client.cancelQueries({ queryKey })
  client.setQueriesData<InfiniteData<Slice<Profile>>>({ queryKey }, (data) => {
    if (!data) return data
    const lost = data.pages.reduce((sum, slice) => sum + slice.items.filter(gone).length, 0)
    return {
      ...data,
      pages: data.pages.map((slice) => ({
        ...slice,
        items: slice.items.filter((profile) => !gone(profile)),
        total: slice.total - lost,
      })),
    }
  })
  void client.invalidateQueries({ queryKey })
  // The number of profiles of each game.
  void client.invalidateQueries({ queryKey: queryKeys.games })
}

/** Only for profiles that no page is showing: they would be asked for again. */
function dropProfiles(client: QueryClient, ids: string[]) {
  ids.forEach((id) => {
    client.removeQueries({ queryKey: queryKeys.profiles.one(id), exact: true })
    client.removeQueries({ queryKey: queryKeys.friends.of(id), exact: true })
  })
  // They may have been friends of others.
  void client.invalidateQueries({ queryKey: queryKeys.profiles.all })
  void client.invalidateQueries({ queryKey: queryKeys.friends.all })
}

export function useRenameAccount(userid: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (label: string) => api<Account>(accountPath(userid), 'PATCH', { label }),
    onSuccess: async (account) => {
      // The name is also shown with each of its profiles and to their friends.
      await client.cancelQueries({ queryKey: queryKeys.account(userid) })
      client.setQueryData(queryKeys.account(userid), account)
      await Promise.all(
        [queryKeys.gameProfiles.all, queryKeys.profiles.all, queryKeys.friends.all].map((queryKey) =>
          client.invalidateQueries({ queryKey }),
        ),
      )
    },
  })
}

/**
 * `unlist` takes what was deleted out of the lists (a successful `remove` already does);
 * `drop` forgets the rest, once its page has been left.
 */
export function useDeleteAccount(account: Account) {
  const client = useQueryClient()
  const unlist = () => cutProfiles(client, ({ userid }) => userid === account.userid)
  const remove = useMutation({ mutationFn: () => api<undefined>(accountPath(account.userid), 'DELETE'), onSuccess: unlist })
  const drop = () => {
    client.removeQueries({ queryKey: queryKeys.account(account.userid) })
    dropProfiles(
      client,
      account.profiles.map(({ profileid }) => profileid),
    )
  }
  return { remove, unlist, drop }
}

export function useUpdateProfile(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (changes: Partial<ProfileFields>) => api<Profile>(profilePath(id), 'PATCH', changes),
    onSuccess: (profile) => {
      client.setQueryData(queryKeys.profiles.one(id), profile)
      void client.invalidateQueries({ queryKey: queryKeys.account(profile.userid) })
      void client.invalidateQueries({ queryKey: queryKeys.gameProfiles.all })
    },
  })
}

/** `unlist` and `drop` as in `useDeleteAccount`. */
export function useDeleteProfile({ profileid, userid }: Profile) {
  const client = useQueryClient()
  const unlist = async () => {
    client.setQueryData<Account>(queryKeys.account(userid), (account) =>
      account && { ...account, profiles: account.profiles.filter((other) => other.profileid !== profileid) },
    )
    await cutProfiles(client, (other) => other.profileid === profileid)
  }
  const remove = useMutation({ mutationFn: () => api<undefined>(profilePath(profileid), 'DELETE'), onSuccess: unlist })
  return { remove, unlist, drop: () => dropProfiles(client, [profileid]) }
}

function useFriendMutation<T>(id: string, mutationFn: (variables: T) => Promise<unknown>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn,
    onSettled: (_data, error) => {
      // "Not found" also means that what is on screen is old.
      if (error && !isApiError(error, ERROR_CODE.notFound)) return
      return Promise.all(
        [queryKeys.friends.of(id), queryKeys.profiles.one(id), queryKeys.gameProfiles.all].map((queryKey) =>
          client.invalidateQueries({ queryKey }),
        ),
      )
    },
  })
}

export function useAddFriend(id: string) {
  return useFriendMutation(id, (friend: string) => api<Friend>(friendsPath(id), 'POST', { friend }))
}

export function useRemoveFriend(id: string) {
  return useFriendMutation(id, (friendId: string) => api<undefined>(friendPath(id, friendId), 'DELETE'))
}
