import { describe, expect, it, vi } from 'vitest'
import { apiError, mockApi } from '@/test/mock-api'
import { api, errorMessage } from './client'

describe('api client', () => {
  it.each([
    [404, 'not_found'],
    [422, 'invalid'],
    [409, 'sample_profile'],
    [409, 'other_game'],
    [403, 'forbidden_host'],
  ])('keeps the contract code of a %i %s', async (status, code) => {
    mockApi({ 'GET /x': apiError(status, code) })
    await expect(api('/x')).rejects.toMatchObject({ status, code })
  })

  it('reports a network failure and a proxy without server as unreachable', async () => {
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('offline')))
    await expect(api('/x')).rejects.toMatchObject({ code: 'unreachable' })
    vi.stubGlobal('fetch', async () => new Response('', { status: 502 }))
    const error = await api('/x').catch((cause: unknown) => cause)
    expect(error).toMatchObject({ code: 'unreachable' })
    expect(errorMessage(error)).toMatch(/No se puede conectar/)
  })

  it('sends JSON content type on every write and accepts 204', async () => {
    const mock = mockApi({ 'DELETE /x': { status: 204 } })
    await expect(api('/x', 'DELETE')).resolves.toBeUndefined()
    expect(mock.calls[0]?.contentType).toBe('application/json')
  })
})
