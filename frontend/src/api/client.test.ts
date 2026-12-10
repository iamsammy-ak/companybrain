import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, UNAUTHENTICATED_EVENT, api, errorMessage, isNotFound, withQuery } from './client'

function respond(status: number, body: unknown, contentType = 'application/json') {
  const fetchMock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => new Response(typeof body === 'string' ? body : JSON.stringify(body), { status, headers: { 'content-type': contentType } }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise
  } catch (error) {
    if (error instanceof ApiError) return error
    throw error
  }
  throw new Error('Expected the request to fail')
}

afterEach(() => vi.unstubAllGlobals())

describe('withQuery', () => {
  it('drops empty values and encodes the rest', () => {
    expect(withQuery('/api/documents', { q: 'net 45', department: '', status: null, page: 2, current_only: true, x: undefined })).toBe('/api/documents?q=net+45&page=2&current_only=true')
    expect(withQuery('/api/home')).toBe('/api/home')
    expect(withQuery('/api/home', {})).toBe('/api/home')
  })
})

describe('api client', () => {
  it('returns parsed JSON and sends the session cookie on the same origin', async () => {
    const fetchMock = respond(200, { ok: true })
    await expect(api.get('/api/home')).resolves.toEqual({ ok: true })
    const init = fetchMock.mock.calls[0][1] as RequestInit
    expect(init.credentials).toBe('same-origin')
    expect(init.method).toBe('GET')
  })

  it('sends JSON bodies with a content type', async () => {
    const fetchMock = respond(200, {})
    await api.post('/api/ask', { question: 'Why?' })
    const init = fetchMock.mock.calls[0][1] as RequestInit
    expect(init.body).toBe('{"question":"Why?"}')
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/json')
  })

  it('lets the browser set the multipart boundary for uploads', async () => {
    const fetchMock = respond(202, { results: [] })
    const form = new FormData()
    form.append('files', new Blob(['x']), 'a.txt')
    await api.upload('/api/documents/upload', form)
    const init = fetchMock.mock.calls[0][1] as RequestInit
    expect(init.body).toBe(form)
    expect((init.headers as Record<string, string>)['Content-Type']).toBeUndefined()
  })

  it('turns the backend error shape into an ApiError', async () => {
    respond(409, { error: { code: 'last_administrator', message: 'At least one administrator must remain.' } })
    const error = await failure(api.patch('/api/admin/users/emp_x', { role: 'employee' }))
    expect(error.status).toBe(409)
    expect(error.code).toBe('last_administrator')
    expect(error.message).toBe('At least one administrator must remain.')
  })

  it('treats 404 as "not found or not available", the same for hidden and missing records', async () => {
    respond(404, { error: { code: 'not_found', message: 'Document not found.' } })
    const error = await failure(api.get('/api/documents/doc_payroll_summary_and_salary_review'))
    expect(error.notFound).toBe(true)
    expect(isNotFound(error)).toBe(true)
    expect(isNotFound(new Error('other'))).toBe(false)
  })

  it('marks 403 as a missing permission', async () => {
    respond(403, { error: { code: 'permission_denied', message: 'Only administrators can do this.' } })
    const error = await failure(api.get('/api/admin/users'))
    expect(error.forbidden).toBe(true)
    expect(error.message).toBe('Only administrators can do this.')
  })

  it('announces an expired session so the app returns to sign-in', async () => {
    respond(401, { error: { code: 'unauthenticated', message: 'Sign in first.' } })
    const listener = vi.fn()
    window.addEventListener(UNAUTHENTICATED_EVENT, listener)
    const error = await failure(api.get('/api/home'))
    window.removeEventListener(UNAUTHENTICATED_EVENT, listener)
    expect(error.unauthenticated).toBe(true)
    expect(listener).toHaveBeenCalledTimes(1)
  })

  it('does not announce a 401 from the sign-in endpoints themselves', async () => {
    respond(401, { error: { code: 'unauthenticated', message: 'Sign in first.' } })
    const listener = vi.fn()
    window.addEventListener(UNAUTHENTICATED_EVENT, listener)
    await failure(api.get('/api/auth/me'))
    window.removeEventListener(UNAUTHENTICATED_EVENT, listener)
    expect(listener).not.toHaveBeenCalled()
  })

  it('keeps a readable message when the error body is not JSON', async () => {
    respond(502, '<html>Bad gateway</html>', 'text/html')
    const error = await failure(api.get('/api/home'))
    expect(error.status).toBe(502)
    expect(error.code).toBe('http_502')
    expect(error.message).toBe('The server could not be reached.')
  })

  it('reads a plain `detail` message when the standard shape is missing', async () => {
    respond(422, { detail: 'The question is too long.' })
    const error = await failure(api.post('/api/ask', {}))
    expect(error.message).toBe('The question is too long.')
  })

  it('reports a network failure as an ApiError with status 0', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch')
      }),
    )
    const error = await failure(api.get('/api/home'))
    expect(error.status).toBe(0)
    expect(error.code).toBe('network')
    expect(error.message).toMatch(/could not be reached/)
  })

  it('lets an aborted request stay an abort', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new DOMException('Aborted', 'AbortError')
      }),
    )
    await expect(api.get('/api/search', { q: 'a' })).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('returns text for non-JSON success responses', async () => {
    respond(200, 'id,at\n1,2026', 'text/csv')
    await expect(api.get('/api/admin/audit/export')).resolves.toBe('id,at\n1,2026')
  })
})

describe('errorMessage', () => {
  it('always gives something to show', () => {
    expect(errorMessage(new ApiError(404, 'not_found', 'Gone.'))).toBe('Gone.')
    expect(errorMessage(new Error('Boom'))).toBe('Boom')
    expect(errorMessage('weird')).toBe('Something went wrong.')
  })
})
