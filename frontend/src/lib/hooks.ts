import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import { FARM_TZ } from './format'
import type { AnimalSummary, Dashboard } from './types'

export const useDashboard = () => useQuery({ queryKey: ['dashboard'], queryFn: () => api<Dashboard>('/dashboard') })
export const useAnimals = () => useQuery({ queryKey: ['animals'], queryFn: () => api<AnimalSummary[]>('/animals') })

// The backend counts days in India time; use the same zone so "today" agrees before the dashboard loads.
const BROWSER_TODAY = new Intl.DateTimeFormat('en-CA', { timeZone: FARM_TZ }).format(new Date())

/** The backend's "today" (Asia/Kolkata, possibly pinned for demos); falls back to today's date in India. */
export function useToday(): string {
  const { data } = useDashboard()
  return data?.today ?? BROWSER_TODAY
}
