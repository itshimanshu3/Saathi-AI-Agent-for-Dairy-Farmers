import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { authApi, setUnauthorizedHandler, tokenStore } from './api'
import { langStore, normLang, setCurrentLang, type Lang } from './lang'
import type { Farmer } from './types'

interface AuthState {
  farmer: Farmer | null
  status: 'loading' | 'signed_in' | 'signed_out'
  login: (phone: string, password: string) => Promise<void>
  register: (body: Record<string, unknown>) => Promise<void>
  logout: () => void
  setFarmer: (f: Farmer) => void
  /** Screen language: the farmer's setting when signed in, else this device's last choice. */
  lang: Lang
  /** Change the language before signing in (the login page toggle). */
  setLang: (l: Lang) => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const [farmer, setFarmerState] = useState<Farmer | null>(null)
  const [status, setStatus] = useState<AuthState['status']>(() => (tokenStore.get() ? 'loading' : 'signed_out'))
  const [guestLang, setGuestLang] = useState<Lang>(() => langStore.get())
  const lang: Lang = farmer ? normLang(farmer.language) : guestLang
  setCurrentLang(lang) // before children render, so date/label helpers agree with the screen

  /** Signed-in farmer; their language also becomes this device's default for the login page. */
  const setFarmer = useCallback((f: Farmer | null) => {
    setFarmerState(f)
    if (f) {
      const l = normLang(f.language)
      langStore.set(l)
      setGuestLang(l)
    }
  }, [])

  const setLang = useCallback((l: Lang) => {
    langStore.set(l)
    setGuestLang(l)
  }, [])

  const logout = useCallback(() => {
    tokenStore.clear()
    setFarmerState(null)
    setStatus('signed_out')
    qc.clear()
  }, [qc])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setFarmerState(null)
      setStatus('signed_out')
      qc.clear()
    })
    return () => setUnauthorizedHandler(null)
  }, [qc])

  useEffect(() => {
    if (!tokenStore.get()) return
    let alive = true
    authApi
      .me()
      .then((f) => {
        if (!alive) return
        setFarmer(f)
        setStatus('signed_in')
      })
      .catch(() => {
        if (!alive) return
        tokenStore.clear()
        setStatus('signed_out')
      })
    return () => {
      alive = false
    }
  }, [setFarmer])

  const login = useCallback(async (phone: string, password: string) => {
    const res = await authApi.login(phone, password)
    tokenStore.set(res.access_token)
    setFarmer(res.farmer)
    setStatus('signed_in')
  }, [setFarmer])

  const register = useCallback(async (body: Record<string, unknown>) => {
    const res = await authApi.register(body)
    tokenStore.set(res.access_token)
    setFarmer(res.farmer)
    setStatus('signed_in')
  }, [setFarmer])

  const value = useMemo(
    () => ({ farmer, status, login, register, logout, setFarmer, lang, setLang }),
    [farmer, status, login, register, logout, setFarmer, lang, setLang],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react/only-export-components
export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
