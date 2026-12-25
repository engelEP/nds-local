// Test data only.
import type { Account, Profile } from './api'

export const profile: Profile = {
  profileid: '9007199254740993',
  userid: '8000000000001',
  gamecd: 'YDQP',
  game_id: 'dq9',
  game_title: 'Dragon Quest IX',
  account_label: '',
  uniquenick: 'erdrick',
  nick: 'Erdrick',
  firstname: '',
  lastname: '',
  friend_code: '103979215105',
  has_friend_list: true,
  friend_count: 1,
  record_count: 3,
  updated_at: '2026-12-20T10:00:00Z',
  is_sample: false,
}

export const account: Account = {
  userid: profile.userid,
  label: '',
  created_at: '2026-12-01T10:00:00Z',
  is_sample: false,
  profiles: [profile],
}

export const sampleProfile: Profile = {
  ...profile,
  profileid: '100000001',
  userid: '1',
  nick: 'Muestra',
  is_sample: true,
}

export const sampleAccount: Account = { ...account, userid: '1', is_sample: true, profiles: [sampleProfile] }
