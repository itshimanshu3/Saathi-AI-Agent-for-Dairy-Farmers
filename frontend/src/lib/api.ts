import { currentLang, tr } from './lang'
import type { Farmer } from './types'

const TOKEN_KEY = 'saathi.token'

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(status: number, message: string, detail?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

let onUnauthorized: (() => void) | null = null

export const tokenStore = {
  get: (): string | null => {
    try {
      return localStorage.getItem(TOKEN_KEY)
    } catch {
      return null
    }
  },
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
}

export function setUnauthorizedHandler(fn: (() => void) | null) {
  onUnauthorized = fn
}

/** Hindi for the server's own error sentences (the server answers in English). */
const SERVER_HI: Record<string, string> = {
  'This phone number is already registered': 'यह मोबाइल नंबर पहले से दर्ज है',
  'Too many attempts. Try again in a few minutes.': 'बहुत बार कोशिश हुई। कुछ मिनट बाद फिर कोशिश करें।',
  'Wrong phone number or password': 'मोबाइल नंबर या पासवर्ड गलत है',
  'This ear-tag number is already registered': 'यह ईयर-टैग नंबर पहले से दर्ज है',
  'You already have an animal with this name': 'इस नाम का पशु पहले से है',
  'Same reminder already exists': 'यही याद-दिहानी पहले से है',
  'Could not understand the audio': 'आवाज़ समझ नहीं आई',
  'Audio too large (max 10 MB)': 'रिकॉर्डिंग बहुत बड़ी है (10 MB तक)',
  'Animal not found': 'पशु नहीं मिला',
  'Record not found': 'रिकॉर्ड नहीं मिला',
  'Invalid or expired token': 'लॉगिन का समय खत्म हो गया, फिर से लॉगिन करें',
}

/** Turn FastAPI's error bodies (string detail or a 422 list) into one readable sentence. */
export function errorMessage(status: number, body: unknown): string {
  const lang = currentLang()
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return (lang === 'hi' && SERVER_HI[detail]) || detail
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((d: { loc?: (string | number)[]; msg?: string }) => {
        const field = (d.loc ?? []).filter((p) => p !== 'body').join('.')
        return field ? `${field}: ${d.msg ?? 'invalid'}` : (d.msg ?? 'invalid')
      })
      .join('; ')
  }
  if (status === 0) return tr(lang, 'Could not reach the server (network error).', 'सर्वर से संपर्क नहीं हो पाया (network error)।')
  if (status >= 500) return tr(lang, 'The server has a problem. Please try again in a while.', 'सर्वर में दिक्कत है। थोड़ी देर बाद कोशिश करें।')
  return tr(lang, `Request failed (${status})`, `अनुरोध नहीं हो पाया (${status})`)
}

type Body = Record<string, unknown> | unknown[] | FormData | undefined

export async function api<T>(path: string, opts: { method?: string; body?: Body; signal?: AbortSignal } = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  const token = tokenStore.get()
  if (token) headers.Authorization = `Bearer ${token}`
  let body: BodyInit | undefined
  if (opts.body instanceof FormData) {
    body = opts.body
  } else if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(opts.body)
  }
  let res: Response
  try {
    res = await fetch(`/api${path}`, { method: opts.method ?? (body ? 'POST' : 'GET'), headers, body, signal: opts.signal })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError(0, errorMessage(0, null))
  }
  if (res.status === 204) return undefined as T
  const text = await res.text()
  let data: unknown = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = { detail: text.slice(0, 200) }
    }
  }
  if (!res.ok) {
    if (res.status === 401 && token) {
      tokenStore.clear()
      onUnauthorized?.()
    }
    throw new ApiError(res.status, errorMessage(res.status, data), data)
  }
  return data as T
}

export const authApi = {
  login: (phone: string, password: string) =>
    api<{ access_token: string; farmer: Farmer }>('/auth/login', { body: { phone, password } }),
  register: (body: Record<string, unknown>) => api<{ access_token: string; farmer: Farmer }>('/auth/register', { body }),
  me: () => api<Farmer>('/auth/me'),
}
