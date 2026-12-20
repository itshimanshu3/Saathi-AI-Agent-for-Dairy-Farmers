import { afterEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, mockFetch } from '../test/utils'
import { api, ApiError, errorMessage, setUnauthorizedHandler, tokenStore } from './api'

afterEach(() => {
  vi.unstubAllGlobals()
  setUnauthorizedHandler(null)
})

describe('errorMessage', () => {
  it('uses a string detail as is', () => {
    expect(errorMessage(409, { detail: 'Tag already registered' })).toBe('Tag already registered')
  })
  it('joins FastAPI 422 field errors without the "body" prefix', () => {
    const body = { detail: [{ loc: ['body', 'tag_id'], msg: 'String should match pattern' }, { loc: ['body', 'weight_kg'], msg: 'too large' }] }
    expect(errorMessage(422, body)).toBe('tag_id: String should match pattern; weight_kg: too large')
  })
  it('explains network and server failures in plain words', () => {
    expect(errorMessage(0, null)).toMatch(/network/)
    expect(errorMessage(503, null)).toMatch(/server/i)
    expect(errorMessage(418, null)).toBe('Request failed (418)')
  })
})

describe('api()', () => {
  it('sends JSON with the bearer token under /api', async () => {
    tokenStore.set('tok-1')
    const f = mockFetch(() => jsonResponse(200, { ok: true }))
    await expect(api('/chat', { body: { text: 'namaste' } })).resolves.toEqual({ ok: true })
    const [url, maybeInit] = f.mock.calls[0]
    const init: RequestInit = maybeInit ?? {}
    expect(url).toBe('/api/chat')
    expect(init.method).toBe('POST')
    expect((init.headers ?? {}) as Record<string, string>).toMatchObject({ Authorization: 'Bearer tok-1', 'Content-Type': 'application/json' })
    expect(init.body).toBe(JSON.stringify({ text: 'namaste' }))
  })

  it('on 401 with a stored token, forgets it and signals sign-out', async () => {
    tokenStore.set('expired')
    const onOut = vi.fn()
    setUnauthorizedHandler(onOut)
    mockFetch(() => jsonResponse(401, { detail: 'Not authenticated' }))
    await expect(api('/auth/me')).rejects.toMatchObject({ status: 401, message: 'Not authenticated' })
    expect(tokenStore.get()).toBeNull()
    expect(onOut).toHaveBeenCalledOnce()
  })

  it('a 401 on the login form itself (no token) does not trigger sign-out', async () => {
    const onOut = vi.fn()
    setUnauthorizedHandler(onOut)
    mockFetch(() => jsonResponse(401, { detail: 'Wrong phone number or password' }))
    await expect(api('/auth/login', { body: { phone: '9000000001', password: 'x' } })).rejects.toBeInstanceOf(ApiError)
    expect(onOut).not.toHaveBeenCalled()
  })

  it('turns a network failure into a readable ApiError with status 0', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new TypeError('Failed to fetch'))))
    await expect(api('/dashboard')).rejects.toMatchObject({ status: 0 })
  })

  it('copes with non-JSON error bodies and empty 204 replies', async () => {
    mockFetch(() => new Response('<html>Bad gateway</html>', { status: 502 }))
    await expect(api('/dashboard')).rejects.toMatchObject({ status: 502, message: '<html>Bad gateway</html>' })
    mockFetch(() => new Response(null, { status: 204 }))
    await expect(api('/animals/1', { method: 'DELETE' })).resolves.toBeUndefined()
  })
})
