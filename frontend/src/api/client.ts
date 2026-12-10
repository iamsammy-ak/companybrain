// One small fetch wrapper for the whole app. Same-origin only; the session is an HttpOnly cookie.
// Every failure becomes an ApiError carrying the backend's `{error: {code, message}}` shape.

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }

  /** A hidden record answers 404 exactly like a missing one. */
  get notFound(): boolean {
    return this.status === 404
  }
  get forbidden(): boolean {
    return this.status === 403
  }
  get unauthenticated(): boolean {
    return this.status === 401
  }
}

export const UNAUTHENTICATED_EVENT = 'cb:unauthenticated'

type QueryValue = string | number | boolean | null | undefined
export type Query = Record<string, QueryValue>

export function withQuery(path: string, query?: Query): string {
  if (!query) return path
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value === null || value === undefined || value === '') continue
    params.set(key, String(value))
  }
  const qs = params.toString()
  return qs ? `${path}?${qs}` : path
}

interface RequestOptions {
  query?: Query
  /** Sent as JSON. */
  body?: unknown
  /** Sent as multipart/form-data (uploads). */
  form?: FormData
  signal?: AbortSignal
}

const FALLBACK: Record<number, string> = {
  401: 'You are signed out. Sign in again to continue.',
  403: 'Your role does not allow this action.',
  404: 'Not found or not available to you.',
  413: 'The file is too large.',
  502: 'The server could not be reached.',
  503: 'The server is not available right now.',
  504: 'The server took too long to answer.',
}

async function parseError(response: Response): Promise<ApiError> {
  let code = `http_${response.status}`
  let message = FALLBACK[response.status] ?? `The request failed (${response.status}).`
  try {
    const data: unknown = await response.json()
    if (data && typeof data === 'object') {
      const err = (data as { error?: { code?: unknown; message?: unknown } }).error
      if (err && typeof err === 'object') {
        if (typeof err.code === 'string') code = err.code
        if (typeof err.message === 'string' && err.message) message = err.message
      } else {
        const detail = (data as { detail?: unknown }).detail
        if (typeof detail === 'string' && detail) message = detail
      }
    }
  } catch {
    // Not JSON (for example a proxy error page): keep the fallback message.
  }
  return new ApiError(response.status, code, message)
}

export async function request<T>(method: string, path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  let payload: BodyInit | undefined
  if (options.form) {
    payload = options.form
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(options.body)
  }

  let response: Response
  try {
    response = await fetch(withQuery(path, options.query), {
      method,
      headers,
      body: payload,
      credentials: 'same-origin',
      signal: options.signal,
    })
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === 'AbortError') throw cause
    throw new ApiError(0, 'network', 'CompanyBrain could not be reached. Check that the server is running.')
  }

  if (!response.ok) {
    const error = await parseError(response)
    if (error.status === 401 && !path.startsWith('/api/auth/')) {
      window.dispatchEvent(new CustomEvent(UNAUTHENTICATED_EVENT))
    }
    throw error
  }
  if (response.status === 204) return undefined as T
  const type = response.headers.get('content-type') ?? ''
  if (!type.includes('application/json')) return (await response.text()) as unknown as T
  return (await response.json()) as T
}

export const api = {
  get: <T>(path: string, query?: Query, signal?: AbortSignal) => request<T>('GET', path, { query, signal }),
  post: <T>(path: string, body?: unknown, query?: Query) => request<T>('POST', path, { body, query }),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, { body }),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, { body }),
  delete: <T>(path: string, query?: Query) => request<T>('DELETE', path, { query }),
  upload: <T>(path: string, form: FormData) => request<T>('POST', path, { form }),
}

/** A message fit for the screen, whatever was thrown. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error && error.message) return error.message
  return 'Something went wrong.'
}

export function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404
}
