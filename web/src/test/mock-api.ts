import { vi } from 'vitest'

type Reply = { status?: number; body?: unknown }
type Handler = Reply | ((body: unknown) => Reply | Promise<Reply>)

export interface Call {
  method: string
  path: string
  body: unknown
  contentType: string | null
}

export const apiError = (status: number, code: string): Reply => ({
  status,
  body: { error: { code, message: code } },
})

/** An answer that never arrives, to look at what is on screen meanwhile. */
export const never = () => new Promise<Reply>(() => {})

/** A fake fetch. Routes are keyed "METHOD /path" without /api; mutate `routes` to change answers. */
export function mockApi(routes: Record<string, Handler>) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET'
    const path = url.replace(/^\/api/, '')
    const body = init.body ? (JSON.parse(String(init.body)) as unknown) : undefined
    calls.push({ method, path, body, contentType: new Headers(init.headers).get('Content-Type') })
    const handler = routes[`${method} ${path}`]
    if (!handler) throw new Error(`No mock for ${method} ${path}`)
    const reply = await (typeof handler === 'function' ? handler(body) : handler)
    const status = reply.status ?? 200
    return new Response(status === 204 ? null : JSON.stringify(reply.body), { status })
  })
  return { calls, routes, writes: () => calls.filter((call) => call.method !== 'GET') }
}
