import { fireEvent, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { apiError, mockApi } from '@/test/mock-api'
import { renderApp } from '@/test/render-app'

const clock = (offset: number) => ({
  server_time: '2026-12-25T12:00:00Z',
  real_time: '2026-12-25T12:00:00Z',
  offset_seconds: offset,
})
const server = {
  started_at: '2026-12-25T10:00:00Z',
  answer_ip: '192.168.1.20',
  bind_host: '0.0.0.0',
  ssl_running: false,
  ports: [{ name: 'dns', protocol: 'udp', port: 53, open: true }],
  counts: { accounts: 1, profiles: 2, records: 3, friends: 4 },
  clock: clock(0),
}

describe('server', () => {
  it('sets the clock reading the input as UTC, then resets it', async () => {
    const mock = mockApi({
      'GET /server': { body: server },
      'GET /server/clock': { body: clock(0) },
      'PUT /server/clock': { body: clock(90000) },
      'DELETE /server/clock': { body: clock(0) },
    })
    const { user } = renderApp('/servidor')
    const input = await screen.findByLabelText('Nueva fecha y hora (UTC)')
    expect(screen.getByRole('button', { name: 'Volver a la hora real' })).toBeDisabled()

    fireEvent.change(input, { target: { value: '1999-01-01T10:00' } })
    await user.click(screen.getByRole('button', { name: 'Cambiar el reloj' }))
    expect(screen.getByRole('alert')).toHaveTextContent('2000')

    fireEvent.change(input, { target: { value: '2030-05-06T07:08' } })
    await user.click(screen.getByRole('button', { name: 'Cambiar el reloj' }))
    expect(await screen.findByText('1 día y 1 hora por delante de la hora real')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Volver a la hora real' }))
    expect(await screen.findByText('En hora real')).toBeInTheDocument()
    expect(mock.writes()).toMatchObject([
      { method: 'PUT', body: { server_time: '2030-05-06T07:08:00Z' } },
      { method: 'DELETE', path: '/server/clock' },
    ])
  })

  it('shows retries instead of a blank page when the server is down', async () => {
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('offline')))
    renderApp('/servidor')
    await waitFor(() => expect(screen.getAllByRole('button', { name: 'Reintentar' })).toHaveLength(2))
    expect(screen.getByRole('navigation', { name: 'Principal' })).toBeInTheDocument()
  })

  it('does not present the last answer as current once the server stops answering', async () => {
    const mock = mockApi({
      'GET /server': { body: { ...server, ssl_running: true } },
      'GET /server/clock': { body: clock(3600) },
      'DELETE /server/clock': { body: clock(0) },
    })
    const { user } = renderApp('/servidor')
    expect(await screen.findByText('En marcha')).toBeInTheDocument()
    mock.routes['GET /server'] = apiError(500, 'boom')
    await user.click(screen.getByRole('button', { name: 'Volver a la hora real' }))
    await screen.findByRole('button', { name: 'Reintentar' })
    expect(screen.queryByText(/En marcha|Abierto|^activo$/)).not.toBeInTheDocument()
    expect(screen.getAllByText('Sin respuesta')).toHaveLength(3)
  })

  it('rejects a year of more than four digits', async () => {
    const mock = mockApi({ 'GET /server': { body: server }, 'GET /server/clock': { body: clock(0) } })
    const { user } = renderApp('/servidor')
    const input = await screen.findByLabelText('Nueva fecha y hora (UTC)')
    fireEvent.change(input, { target: { value: '20301-01-01T10:00' } })
    expect(input).toHaveValue('20301-01-01T10:00')
    await user.click(screen.getByRole('button', { name: 'Cambiar el reloj' }))
    expect(screen.getByRole('alert')).toHaveTextContent('2000')
    expect(mock.writes()).toHaveLength(0)
  })
})
