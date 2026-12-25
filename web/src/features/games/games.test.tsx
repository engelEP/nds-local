import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { apiError, mockApi, never } from '@/test/mock-api'
import { renderApp } from '@/test/render-app'

const game = (id: string, title: string, profiles: number) => ({
  id,
  title,
  has_downloads: true,
  has_records: id === 'fe11',
  has_friends: true,
  profile_count: profiles,
})
const dq9 = game('dq9', 'Dragon Quest IX', 1)
const fe11 = game('fe11', 'Fire Emblem: Shadow Dragon', 3)

const week = (index: number) => {
  const day = (offset: number) => new Date(Date.UTC(2026, 11, 24 + offset * 7, 8)).toISOString()
  return { index, name: `Sale ${index + 1}`, starts_at: day(index), ends_at: day(index + 1) }
}
const weekPage = (page: number) => ({
  body: {
    items: Array.from({ length: page < 3 ? 20 : page === 3 ? 12 : 0 }, (_, i) => week((page - 1) * 20 + i)),
    page,
    page_size: 20,
    total: 52,
    pages: 3,
  },
})
const clock = (offset: number) => ({
  server_time: '2026-12-25T12:00:00Z',
  real_time: '2026-12-25T12:00:00Z',
  offset_seconds: offset,
})

const dragonQuest = (offset = 0) => ({
  'GET /games/dq9': { body: dq9 },
  'GET /server/clock': { body: clock(offset) },
  'GET /dragon-quest/weeks/current': { body: week(0) },
  'GET /dragon-quest/weeks?page=1&page_size=20': weekPage(1),
  'GET /dragon-quest/weeks?page=2&page_size=20': weekPage(2),
  'GET /dragon-quest/weeks?page=3&page_size=20': weekPage(3),
  'GET /dragon-quest/weeks?page=9&page_size=20': weekPage(9),
})

describe('games', () => {
  it('lists what the server serves', async () => {
    mockApi({ 'GET /games': { body: [dq9, fe11] } })
    renderApp('/juegos')
    const link = await screen.findByRole('link', { name: 'Abrir Fire Emblem: Shadow Dragon' })
    expect(link).toHaveAttribute('href', '/juegos/fe11')
    expect(screen.getByText('Contenido descargable, registros en línea y lista de amigos.')).toBeInTheDocument()
    expect(screen.getByText('1 perfil')).toBeInTheDocument()
    expect(screen.getByText('3 perfiles')).toBeInTheDocument()
  })

  it('names the other games and links to them', async () => {
    const other = { ...game('other', '', 2), title: null, has_downloads: false, has_friends: false }
    mockApi({ 'GET /games': { body: [dq9, other] } })
    renderApp('/')
    expect(await screen.findByRole('link', { name: 'Abrir Otros juegos' })).toHaveAttribute('href', '/juegos/other')
    expect(screen.getByRole('navigation', { name: 'Principal' })).toHaveTextContent('JuegosServidor')
  })

  it('says so for an unknown game', async () => {
    mockApi({ 'GET /games/nada': apiError(404, 'not_found'), 'GET /games/nada/profiles?limit=5': apiError(404, 'not_found') })
    renderApp('/juegos/nada')
    expect(await screen.findByRole('heading', { name: 'Juego no encontrado' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Todos los juegos' })).toBeInTheDocument()
  })
})

describe('tabs of a game', () => {
  const profiles = { 'GET /games/dq9/profiles?limit=5': { body: { items: [], next_cursor: null, total: 0 } } }
  const fireEmblem = {
    'GET /games/fe11': { body: fe11 },
    'GET /games/fe11/profiles?limit=5': { body: { items: [], next_cursor: null, total: 0 } },
  }
  const tabs = async (title: string) =>
    within(await screen.findByRole('navigation', { name: `Secciones de ${title}` })).getAllByRole('link')

  it('opens a game on its first tab, replacing the address', async () => {
    mockApi({ ...dragonQuest(), 'GET /games': { body: [dq9] } })
    const { user, router } = renderApp('/juegos')
    await user.click(await screen.findByRole('link', { name: 'Abrir Dragon Quest IX' }))
    expect(await screen.findByText('Sale 2')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/juegos/dq9/calendario')
    expect((await tabs('Dragon Quest IX')).map((link) => link.textContent)).toEqual(['Calendario', 'Perfiles'])
    await router.navigate(-1)
    expect(router.state.location.pathname).toBe('/juegos')
  })

  it('changes tab keeping the focus on it', async () => {
    mockApi({ ...dragonQuest(), ...profiles })
    const { user, router } = renderApp('/juegos/dq9/calendario')
    const [calendar, list] = await tabs('Dragon Quest IX')
    expect(calendar).toHaveAttribute('aria-current', 'page')
    list?.focus()
    await user.keyboard('{Enter}')
    expect(await screen.findByText(/Todavía no hay perfiles/)).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/juegos/dq9/perfiles')
    expect(list).toHaveAttribute('aria-current', 'page')
    expect(list).toHaveFocus()
  })

  it('shows the tabs of a game that only has profiles', async () => {
    mockApi(fireEmblem)
    const { router } = renderApp('/juegos/fe11')
    expect((await tabs('Fire Emblem: Shadow Dragon')).map((link) => link.textContent)).toEqual(['Perfiles'])
    expect(router.state.location.pathname).toBe('/juegos/fe11/perfiles')
  })

  it.each(['nada', 'calendario'])('goes to the first tab from the unknown tab %s', async (name) => {
    mockApi(fireEmblem)
    const { router } = renderApp(`/juegos/fe11/${name}`)
    await waitFor(() => expect(router.state.location.pathname).toBe('/juegos/fe11/perfiles'))
  })
})

describe('dragon quest calendar', () => {
  it('keeps the page in the address', async () => {
    mockApi(dragonQuest())
    const { user, router } = renderApp('/juegos/dq9/calendario?pagina=2')
    expect(await screen.findByText('Sale 21')).toBeInTheDocument()
    expect(screen.getByText('21–40 de 52')).toBeInTheDocument()
    const last = screen.getByRole('button', { name: 'Página 3' })
    await user.click(last)
    expect(await screen.findByText('Sale 52')).toBeInTheDocument()
    expect(router.state.location.search).toBe('?pagina=3')
    expect(last).toHaveFocus()
    await user.click(screen.getByRole('button', { name: 'Página 1' }))
    await waitFor(() => expect(router.state.location.search).toBe(''))
  })

  it.each([
    ['abc', ''],
    ['-2', ''],
    ['9', '?pagina=3'],
  ])('copes with page %s', async (value, search) => {
    mockApi(dragonQuest())
    const { router } = renderApp(`/juegos/dq9/calendario?pagina=${value}`)
    expect(await screen.findByText(search ? 'Sale 52' : 'Sale 2')).toBeInTheDocument()
    if (search) expect(router.state.location.search).toBe(search)
  })

  it('moves the clock to the chosen week only after confirming, and shows the first page', async () => {
    const mock = mockApi({ ...dragonQuest(), 'PUT /server/clock': { body: clock(500) } })
    const { user, router } = renderApp('/juegos/dq9/calendario?pagina=2')
    await user.click(await screen.findByRole('button', { name: /Ir a la semana Sale 21,/ }))
    const dialog = screen.getByRole('alertdialog')
    expect(dialog).toHaveTextContent('tienda de Fire Emblem')
    expect(mock.writes()).toHaveLength(0)
    mock.routes['GET /server/clock'] = { body: clock(500) }
    await user.click(within(dialog).getByRole('button', { name: 'Cambiar el reloj' }))

    expect(await screen.findByText('El reloj del servidor está cambiado.')).toBeInTheDocument()
    await waitFor(() => expect(router.state.location.search).toBe(''))
    expect(mock.writes()).toMatchObject([
      { method: 'PUT', path: '/server/clock', body: { server_time: week(20).starts_at } },
    ])
  })

  it('goes back to real time and asks for the weeks again', async () => {
    const mock = mockApi({ ...dragonQuest(3600), 'DELETE /server/clock': { body: clock(0) } })
    const { user } = renderApp('/juegos/dq9/calendario')
    await screen.findByText('Sale 2')
    const before = mock.calls.filter(({ path }) => path.startsWith('/dragon-quest')).length
    await user.click(await screen.findByRole('button', { name: 'Volver a la hora real' }))
    expect(await screen.findByText('Reloj en hora real')).toBeInTheDocument()
    expect(screen.queryByText('El reloj del servidor está cambiado.')).not.toBeInTheDocument()
    await waitFor(() =>
      expect(mock.calls.filter(({ path }) => path.startsWith('/dragon-quest')).length).toBe(before + 2),
    )
  })
})

describe('dragon quest, when things change or fail', () => {
  const calendar = () => screen.getByRole('heading', { name: 'Calendario de 52 semanas' })

  it('does not show a cached page of the old calendar after the clock moves', async () => {
    const mock = mockApi({ ...dragonQuest(), 'PUT /server/clock': { body: clock(500) } })
    const { user, router } = renderApp('/juegos/dq9/calendario')
    await screen.findByText('Sale 2')
    await user.click(screen.getByRole('button', { name: 'Página 2' }))
    await user.click(await screen.findByRole('button', { name: /Ir a la semana Sale 21,/ }))
    mock.routes['GET /server/clock'] = { body: clock(500) }
    mock.routes['GET /dragon-quest/weeks?page=1&page_size=20'] = never
    await user.click(screen.getByRole('button', { name: 'Cambiar el reloj' }))
    await waitFor(() => expect(router.state.location.search).toBe(''))
    expect(screen.queryByText('Sale 2')).not.toBeInTheDocument()
    await waitFor(() => expect(calendar()).toHaveFocus())
  })

  it('asks once for the weeks when the countdown ends', async () => {
    const soon = { ...week(0), ends_at: '2026-12-25T12:00:01.000Z' }
    const mock = mockApi({ ...dragonQuest(), 'GET /dragon-quest/weeks/current': { body: soon } })
    renderApp('/juegos/dq9/calendario')
    const asked = () => mock.calls.filter(({ path }) => path.endsWith('/current')).length
    await waitFor(() => expect(asked()).toBe(2), { timeout: 3000 })
    // The server still answers the old week: no loop.
    await new Promise((resolve) => setTimeout(resolve, 1500))
    expect(asked()).toBe(2)
  })

  it('keeps the pagination when a page fails', async () => {
    mockApi({ ...dragonQuest(), 'GET /dragon-quest/weeks?page=2&page_size=20': apiError(500, 'boom') })
    const { user } = renderApp('/juegos/dq9/calendario')
    await screen.findByText('Sale 2')
    await user.click(screen.getByRole('button', { name: 'Página 2' }))
    await screen.findByRole('button', { name: 'Reintentar' })
    await user.click(screen.getByRole('button', { name: 'Página 1' }))
    expect(await screen.findByText('Sale 2')).toBeInTheDocument()
  })
})
