export const ERROR_CODE = {
  notFound: 'not_found',
  invalid: 'invalid',
  sampleProfile: 'sample_profile',
  otherGame: 'other_game',
  forbiddenHost: 'forbidden_host',
  /** No answer from the server: never sent by it. */
  unreachable: 'unreachable',
  unknown: 'unknown',
} as const

type ApiErrorCode = (typeof ERROR_CODE)[keyof typeof ERROR_CODE]

const CONTRACT_CODES: readonly string[] = [
  ERROR_CODE.notFound,
  ERROR_CODE.invalid,
  ERROR_CODE.sampleProfile,
  ERROR_CODE.otherGame,
  ERROR_CODE.forbiddenHost,
]

const MESSAGES: Record<ApiErrorCode, string> = {
  [ERROR_CODE.notFound]: 'Ya no existe en el servidor.',
  [ERROR_CODE.invalid]: 'El servidor no admite ese valor.',
  [ERROR_CODE.sampleProfile]: 'El perfil de ejemplo no se puede cambiar.',
  [ERROR_CODE.otherGame]: 'Ese perfil es de otro juego.',
  [ERROR_CODE.forbiddenHost]: 'El servidor no admite esta dirección. Ábrelo desde el propio ordenador.',
  [ERROR_CODE.unreachable]: 'No se puede conectar con el servidor. Comprueba que está en marcha.',
  [ERROR_CODE.unknown]: 'El servidor ha fallado. Revisa su registro.',
}

export class ApiError extends Error {
  readonly code: ApiErrorCode
  readonly status: number

  constructor(code: ApiErrorCode, status: number, detail?: string) {
    super(detail ?? code)
    this.name = 'ApiError'
    this.code = code
    this.status = status
  }
}

export function isApiError(error: unknown, code: ApiErrorCode) {
  return error instanceof ApiError && error.code === code
}

export function errorMessage(error: unknown) {
  return MESSAGES[error instanceof ApiError ? error.code : ERROR_CODE.unknown]
}

function contractError(body: unknown): { code: ApiErrorCode; message: string } | null {
  if (typeof body !== 'object' || body === null || !('error' in body)) return null
  const error = body.error
  if (typeof error !== 'object' || error === null || !('code' in error)) return null
  const code = String(error.code)
  return {
    code: CONTRACT_CODES.includes(code) ? (code as ApiErrorCode) : ERROR_CODE.unknown,
    message: 'message' in error ? String(error.message) : code,
  }
}

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

export async function api<T>(path: string, method: Method = 'GET', body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: method === 'GET' ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(ERROR_CODE.unreachable, 0)
  }

  if (response.status === 204) return undefined as T

  let data: unknown
  try {
    data = await response.json()
  } catch {
    // Not our server's JSON: a proxy with nothing behind it, or a crash page.
    throw new ApiError(response.status >= 500 ? ERROR_CODE.unreachable : ERROR_CODE.unknown, response.status)
  }

  if (!response.ok) {
    const error = contractError(data)
    throw new ApiError(error?.code ?? ERROR_CODE.unknown, response.status, error?.message)
  }
  return data as T
}
