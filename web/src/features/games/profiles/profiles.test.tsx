import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { apiError, mockApi, never } from '@/test/mock-api'
import { renderApp } from '@/test/render-app'
import type { Profile } from './api'
import { account, profile, sampleAccount, sampleProfile } from './fixtures'

const id = profile.profileid
const at = `/juegos/dq9/perfiles/${id}`
const tab = '/juegos/dq9/perfiles'
const slice = (items: unknown[], next: string | null = null, total = items.length) => ({
  body: { items, next_cursor: next, total },
})
const game = (gameId: string, title: string | null, profiles: number) => ({
  body: {
    id: gameId,
    title,
    has_downloads: title !== null,
    has_records: title !== null,
    has_friends: title !== null,
    profile_count: profiles,
  },
})
const dq9 = { 'GET /games/dq9': game('dq9', 'Dragon Quest IX', 1) }
const detail = {
  [`GET /profiles/${id}`]: { body: profile },
  [`GET /profiles/${id}/friends`]: {
    body: [{ profileid: '42', known: false, uniquenick: '', friend_code: null, account_label: '' }],
  },
  [`GET /accounts/${account.userid}`]: { body: account },
}
const list = (items: unknown[] = [profile]) => ({ ...dq9, 'GET /games/dq9/profiles?limit=5': slice(items) })

describe('profiles of a game', () => {
  it('shows a card for each profile, and the sample marked', async () => {
    mockApi(list([{ ...profile, account_label: 'Salón' }, sampleProfile]))
    renderApp(tab)
    const link = await screen.findByRole('link', { name: 'Ver perfil Erdrick, Salón' })
    expect(link).toHaveAttribute('href', at)
    const card = screen.getByRole('region', { name: 'Erdrick' })
    expect(card).toHaveTextContent('Nick en línea: erdrick')
    expect(card).toHaveTextContent('1039 7921 5105')
    expect(card).toHaveTextContent('1 amigo · 3 registros · cambiado el')
    expect(within(screen.getByRole('region', { name: /Muestra/ })).getByText('Ejemplo')).toBeInTheDocument()
    expect(screen.queryByText(/Todavía no hay perfiles/)).not.toBeInTheDocument()
  })

  it('leaves out what a profile does not have', async () => {
    mockApi(list([{ ...profile, uniquenick: 'Erdrick', friend_code: null, has_friend_list: false }]))
    renderApp(tab)
    const card = await screen.findByRole('region', { name: 'Erdrick' })
    expect(card).toHaveTextContent(`Consola ${account.userid}`)
    expect(card).not.toHaveTextContent(/Nick en línea|amigo|Copiar/)
    expect(within(card).queryByRole('button')).not.toBeInTheDocument()
  })

  it('explains the empty state', async () => {
    mockApi(list([sampleProfile]))
    renderApp(tab)
    expect(await screen.findByText(/después de la primera conexión/)).toBeInTheDocument()
    expect(screen.getByText('Ejemplo')).toBeInTheDocument()
  })

  it('offers a retry when the server is unreachable', async () => {
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('offline')))
    const { user } = renderApp(tab)
    expect(await screen.findByRole('alert')).toHaveTextContent('No se puede conectar')
    mockApi(list())
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByRole('region', { name: 'Erdrick' })).toBeInTheDocument()
  })

  it('shows the game code of the games the server does not know', async () => {
    const unknown = { ...profile, game_id: null, game_title: null, gamecd: 'ABCD' }
    mockApi({
      'GET /games/other': game('other', null, 1),
      'GET /games/other/profiles?limit=5': slice([unknown]),
    })
    renderApp('/juegos/other')
    expect(await screen.findByRole('heading', { name: 'Otros juegos' })).toBeInTheDocument()
    expect(screen.getByText(/no conoce estos juegos, pero guarda sus perfiles/)).toBeInTheDocument()
    expect(await screen.findByText('Código de juego: ABCD')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Ver perfil/ })).toHaveAttribute('href', `/juegos/other/perfiles/${id}`)
  })

  it('goes to the games when there are no other games left', async () => {
    mockApi({ 'GET /games/other': apiError(404, 'not_found'), 'GET /games': { body: [] }, 'GET /games/other/profiles?limit=5': apiError(404, 'not_found') })
    const { router } = renderApp('/juegos/other/perfiles')
    await waitFor(() => expect(router.state.location.pathname).toBe('/juegos'))
  })
})

describe('profiles in slices', () => {
  const many: Profile[] = Array.from({ length: 8 }, (_, i) => ({
    ...profile,
    profileid: `${100 + i}`,
    userid: `${900 + i}`,
    nick: `Jugador ${i}`,
  }))
  const names = () => screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent)

  /** A server with a keyset cursor over a list the test can change. */
  function serve() {
    let all = [...many]
    const answer = (after: string | null, limit: number) => () => {
      const rest = after === null ? all : all.filter(({ profileid }) => profileid > after)
      const items = rest.slice(0, limit)
      return slice(items, rest.length > limit ? (items.at(-1)?.profileid ?? null) : null, all.length)
    }
    const routes: Parameters<typeof mockApi>[0] = {
      'GET /games/dq9': () => game('dq9', 'Dragon Quest IX', all.length),
      'GET /games/dq9/profiles?limit=5': answer(null, 5),
    }
    for (const one of many) {
      routes[`GET /games/dq9/profiles?limit=10&cursor=${one.profileid}`] = answer(one.profileid, 10)
      routes[`GET /profiles/${one.profileid}`] = { body: { ...one, has_friend_list: false } }
      routes[`GET /accounts/${one.userid}`] = { body: { ...account, userid: one.userid, profiles: [one] } }
      routes[`DELETE /profiles/${one.profileid}`] = () => {
        all = all.filter((other) => other.profileid !== one.profileid)
        return { status: 204 }
      }
    }
    return mockApi(routes)
  }

  it('loads five, then the rest, and keeps the list after visiting a profile', async () => {
    serve()
    const { user } = renderApp(tab)
    expect(await screen.findByText('5 de 8')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Cargar más' }))
    expect(await screen.findByText('8 de 8')).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: `Ver perfil Jugador 6, Consola 906` }))
    await user.click(await screen.findByRole('link', { name: 'Perfiles del juego' }))
    expect(screen.getByText('8 de 8')).toBeInTheDocument()
  })

  it('updates the list and the count after deleting, and Back does not bring the profile', async () => {
    serve()
    const { user, router } = renderApp(tab)
    await user.click(await screen.findByRole('button', { name: 'Cargar más' }))
    await screen.findByText('8 de 8')
    expect(screen.getByText(/8 perfiles/)).toBeInTheDocument()
    // The profile the cursor came from.
    await user.click(screen.getByRole('link', { name: 'Ver perfil Jugador 4, Consola 904' }))
    await user.click(await screen.findByRole('button', { name: 'Borrar perfil' }))
    await user.click(screen.getByRole('button', { name: 'Borrar definitivamente' }))

    expect(await screen.findByText('7 de 7')).toBeInTheDocument()
    expect(await screen.findByText(/7 perfiles/)).toBeInTheDocument()
    expect(names()).toEqual([0, 1, 2, 3, 5, 6, 7].map((i) => `Jugador ${i}`))
    await router.navigate(-1)
    expect(router.state.location.pathname).toBe(tab)
    expect(screen.queryByRole('heading', { name: 'Jugador 4' })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Apodo')).not.toBeInTheDocument()
  })
})

describe('profile detail', () => {
  it('validates, then sends only the changed fields', async () => {
    const mock = mockApi({
      ...detail,
      [`PATCH /profiles/${id}`]: (body) => ({ body: { ...profile, ...(body as object) } }),
    })
    const { user } = renderApp(at)
    const nick = await screen.findByLabelText('Apodo')
    const save = screen.getByRole('button', { name: 'Guardar cambios' })
    expect(save).toBeDisabled()

    await user.clear(nick)
    await user.type(nick, 'Peña')
    expect(nick).toHaveAccessibleDescription(/Sin tildes/)
    expect(save).toBeDisabled()
    await user.clear(nick)
    await user.type(nick, 'a\\b')
    expect(save).toBeDisabled()
    await user.clear(nick)
    await user.type(nick, 'x'.repeat(33))
    expect(nick).toHaveAccessibleDescription(/Máximo 32/)

    await user.clear(nick)
    await user.type(nick, 'Solo')
    await user.clear(screen.getByLabelText('Nick en línea'))
    await user.click(save)

    expect(await screen.findByText('Perfil guardado')).toBeInTheDocument()
    expect(mock.writes()).toMatchObject([{ method: 'PATCH', body: { nick: 'Solo', uniquenick: '' } }])
    expect(Object.keys(mock.writes()[0]?.body as object)).toHaveLength(2)
  })

  it.each([
    [422, 'invalid', /código de 12 cifras/],
    [409, 'other_game', /otro juego/],
  ])('explains a %i when adding a friend', async (status, code, message) => {
    const mock = mockApi({ ...detail, [`POST /profiles/${id}/friends`]: apiError(status, code) })
    const { user } = renderApp(at)
    const input = await screen.findByLabelText('Código de amigo o id de perfil')
    await user.type(input, '1234-5678-9012')
    await user.click(screen.getByRole('button', { name: 'Añadir amigo' }))
    await waitFor(() => expect(input).toHaveAccessibleDescription(message))
    expect(input).toHaveValue('1234-5678-9012')
    expect(mock.writes()[0]?.body).toEqual({ friend: '1234-5678-9012' })
  })

  it('names unknown friends and removes them', async () => {
    const mock = mockApi({ ...detail, [`DELETE /profiles/${id}/friends/42`]: { status: 204 } })
    const { user } = renderApp(at)
    expect(await screen.findByText('Sin perfil en este servidor')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Quitar al amigo 42' }))
    expect(await screen.findByText('Amigo quitado')).toBeInTheDocument()
    expect(mock.writes()).toMatchObject([{ method: 'DELETE', path: `/profiles/${id}/friends/42` }])
  })

  it('opens a profile under the wrong game at its own address', async () => {
    mockApi({ ...detail })
    const { router } = renderApp(`/juegos/fe11/perfiles/${id}`)
    await waitFor(() => expect(router.state.location.pathname).toBe(at))
    expect(await screen.findByLabelText('Apodo')).toBeInTheDocument()
  })

  it('hides friends when the game has no list', async () => {
    mockApi({ ...detail, [`GET /profiles/${id}`]: { body: { ...profile, has_friend_list: false } } })
    renderApp(at)
    expect(await screen.findByLabelText('Apodo')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Amigos' })).not.toBeInTheDocument()
  })

  it('deletes only after a confirmation that names what is lost', async () => {
    const mock = mockApi({
      ...detail,
      [`DELETE /profiles/${id}`]: { status: 204 },
      ...list([]),
    })
    const { user, router } = renderApp(at)
    await user.click(await screen.findByRole('button', { name: 'Borrar perfil' }))
    const dialog = screen.getByRole('alertdialog')
    expect(dialog).toHaveTextContent('3 registros y 1 amigo')
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
    expect(mock.writes()).toHaveLength(0)

    await user.click(screen.getByRole('button', { name: 'Borrar perfil' }))
    await user.click(screen.getByRole('button', { name: 'Borrar definitivamente' }))
    await waitFor(() => expect(router.state.location.pathname).toBe(tab))
    expect(mock.writes()).toMatchObject([{ method: 'DELETE', path: `/profiles/${id}` }])
  })

  it('shows the sample profile and its friends without any way to change them', async () => {
    mockApi({
      [`GET /profiles/${sampleProfile.profileid}`]: { body: sampleProfile },
      [`GET /profiles/${sampleProfile.profileid}/friends`]: {
        body: [{ profileid: '7', known: true, uniquenick: 'amiga', friend_code: null, account_label: 'Sala' }],
      },
      [`GET /accounts/${sampleProfile.userid}`]: { body: sampleAccount },
    })
    renderApp(`/juegos/dq9/perfiles/${sampleProfile.profileid}`)
    expect(await screen.findByText('amiga')).toBeInTheDocument()
    expect(screen.getByLabelText('Apodo')).toBeDisabled()
    expect(await screen.findByText('Consola 1')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Guardar|Borrar|Quitar|Añadir|nombre/ })).not.toBeInTheDocument()
  })
})

describe('console of a profile', () => {
  const other = {
    ...profile,
    profileid: '500',
    gamecd: 'YFEP',
    game_id: 'fe11',
    game_title: 'Fire Emblem',
    nick: 'Marth',
    record_count: 2,
    friend_count: 0,
  }
  const both = { ...account, profiles: [profile, other] }
  const routes = { ...detail, [`GET /accounts/${account.userid}`]: { body: both }, ...list() }

  it('names it, links its other profiles and saves a new name', async () => {
    const mock = mockApi({
      ...routes,
      [`PATCH /accounts/${account.userid}`]: (body) => {
        const renamed = { ...both, label: (body as { label: string }).label }
        mock.routes[`GET /accounts/${account.userid}`] = { body: renamed }
        return { body: renamed }
      },
    })
    const { user } = renderApp(at)
    const link = await screen.findByRole('link', { name: 'Marth Fire Emblem' })
    expect(link).toHaveAttribute('href', '/juegos/fe11/perfiles/500')
    expect(screen.getByText(`Consola ${account.userid}`)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Cambiar el nombre/ }))
    await user.type(screen.getByLabelText('Nombre de la consola'), '  Salón  ')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('Salón')).toBeInTheDocument()
    expect(mock.writes()).toMatchObject([{ method: 'PATCH', body: { label: 'Salón' } }])
  })

  it('deletes it after naming what every game loses', async () => {
    const mock = mockApi({ ...routes })
    mock.routes[`DELETE /accounts/${account.userid}`] = () => {
      mock.routes['GET /games/dq9/profiles?limit=5'] = never
      mock.routes['GET /games/dq9'] = game('dq9', 'Dragon Quest IX', 0)
      mock.routes[`GET /profiles/${id}`] = apiError(404, 'not_found')
      return { status: 204 }
    }
    const { user, router } = renderApp(tab)
    await user.click(await screen.findByRole('link', { name: /Ver perfil Erdrick/ }))
    await user.click(await screen.findByRole('button', { name: 'Borrar consola' }))
    const dialog = screen.getByRole('alertdialog')
    expect(dialog).toHaveTextContent('2 perfiles, 5 registros y 1 amigo')
    expect(dialog).toHaveTextContent('Dragon Quest IX: Erdrick')
    expect(dialog).toHaveTextContent('Fire Emblem: Marth')
    await user.click(within(dialog).getByRole('button', { name: 'Borrar definitivamente' }))

    expect(await screen.findByText('Consola borrada')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe(tab)
    // Before the list answers again.
    expect(screen.getByText('0 de 0')).toBeInTheDocument()
    expect(await screen.findByText(/0 perfiles/)).toBeInTheDocument()

    await router.navigate(-1)
    expect(screen.queryByLabelText('Apodo')).not.toBeInTheDocument()
    await router.navigate(at)
    expect(await screen.findByRole('alert')).toHaveTextContent('Ya no existe')
    expect(screen.queryByLabelText('Apodo')).not.toBeInTheDocument()
  })

  it('leaves when the console was already deleted elsewhere', async () => {
    mockApi({ ...routes, [`DELETE /accounts/${account.userid}`]: apiError(404, 'not_found') })
    const { user, router } = renderApp(at)
    await user.click(await screen.findByRole('button', { name: 'Borrar consola' }))
    await user.click(screen.getByRole('button', { name: 'Borrar definitivamente' }))
    expect(await screen.findByText('Ya no existe en el servidor.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => expect(router.state.location.pathname).toBe(tab))
  })
})

describe('deleting a profile', () => {
  async function deleteProfile(user: ReturnType<typeof renderApp>['user']) {
    await user.click(await screen.findByRole('button', { name: 'Borrar perfil' }))
    await user.click(screen.getByRole('button', { name: 'Borrar definitivamente' }))
  }

  it('forgets it, before the list answers and after going back', async () => {
    const mock = mockApi({ ...detail, ...list() })
    mock.routes[`DELETE /profiles/${id}`] = () => {
      mock.routes['GET /games/dq9/profiles?limit=5'] = never
      mock.routes[`GET /profiles/${id}`] = apiError(404, 'not_found')
      return { status: 204 }
    }
    const { user, router } = renderApp(tab)
    await user.click(await screen.findByRole('link', { name: /Ver perfil Erdrick/ }))
    await deleteProfile(user)

    await waitFor(() => expect(router.state.location.pathname).toBe(tab))
    expect(await screen.findByText('0 de 0')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Ver perfil Erdrick/ })).not.toBeInTheDocument()

    await router.navigate(-1)
    expect(screen.queryByLabelText('Apodo')).not.toBeInTheDocument()
    await router.navigate(at)
    expect(await screen.findByRole('alert')).toHaveTextContent('Ya no existe')
    expect(screen.queryByLabelText('Apodo')).not.toBeInTheDocument()
  })

  it('leaves a profile that was already deleted elsewhere', async () => {
    mockApi({ ...detail, ...list([]), [`DELETE /profiles/${id}`]: apiError(404, 'not_found') })
    const { user, router } = renderApp(at)
    await deleteProfile(user)
    expect(await screen.findByText('Ya no existe en el servidor.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => expect(router.state.location.pathname).toBe(tab))
  })
})

describe('removing a friend', () => {
  const friendsPath = `GET /profiles/${id}/friends`
  const remove = async (user: ReturnType<typeof renderApp>['user']) =>
    user.click(await screen.findByRole('button', { name: 'Quitar al amigo 42' }))

  it('says so although the row is gone first, and keeps the focus in the list', async () => {
    const mock = mockApi({ ...detail })
    mock.routes[`DELETE /profiles/${id}/friends/42`] = () => {
      mock.routes[friendsPath] = { body: [] }
      mock.routes[`GET /profiles/${id}`] = () =>
        new Promise((resolve) => setTimeout(() => resolve({ body: profile }), 100))
      return { status: 204 }
    }
    const { user } = renderApp(at)
    await remove(user)
    expect(await screen.findByText('Amigo quitado')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Amigos' })).toHaveFocus())
  })

  it('refreshes the list when the friend was already gone', async () => {
    const mock = mockApi({ ...detail })
    mock.routes[`DELETE /profiles/${id}/friends/42`] = () => {
      mock.routes[friendsPath] = { body: [] }
      return apiError(404, 'not_found')
    }
    const { user } = renderApp(at)
    await remove(user)
    expect(await screen.findByText('Ya no existe en el servidor.')).toBeInTheDocument()
    expect(await screen.findByText('Sin amigos.')).toBeInTheDocument()
  })
})

describe('profile edits', () => {
  it('forgets a failed save when typing again or discarding', async () => {
    mockApi({ ...detail, [`PATCH /profiles/${id}`]: apiError(500, 'boom') })
    const { user } = renderApp(at)
    const nick = await screen.findByLabelText('Apodo')
    const fail = async () => {
      await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
      expect(await screen.findByRole('alert')).toHaveTextContent('El servidor ha fallado')
    }
    await user.type(nick, 'x')
    await fail()
    await user.type(nick, 'y')
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
    await fail()
    await user.click(screen.getByRole('button', { name: 'Descartar' }))
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
  })

  it('stops holding a field that was typed back to its value', async () => {
    const mock = mockApi({ ...detail, [`DELETE /profiles/${id}/friends/42`]: { status: 204 } })
    const { user } = renderApp(at)
    const nick = await screen.findByLabelText('Apodo')
    await user.type(nick, 'x{Backspace}')
    mock.routes[`GET /profiles/${id}`] = { body: { ...profile, nick: 'Otro' } }
    await user.click(await screen.findByRole('button', { name: 'Quitar al amigo 42' }))
    await waitFor(() => expect(nick).toHaveValue('Otro'))
  })
})
