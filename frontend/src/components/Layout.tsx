import { clsx } from 'clsx'
import {
  BarChart3, Bell, BookOpen, CalendarHeart, FlaskConical, IndianRupee, LayoutDashboard, LogOut, Menu, MessageCircle,
  Settings, Sprout, Workflow, X,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { useT } from '../lib/i18n'

interface NavItem {
  to: string
  label: string
  hi: string
  /** Short label for the mobile bottom bar [English, Hindi]. */
  short?: [string, string]
  icon: ReactNode
  primary?: boolean
}

const NAV: NavItem[] = [
  { to: '/', label: 'Home', hi: 'होम', short: ['Home', 'होम'], icon: <LayoutDashboard className="size-5" />, primary: true },
  { to: '/chat', label: 'Saathi chat', hi: 'साथी से बात', short: ['Chat', 'बात'], icon: <MessageCircle className="size-5" />, primary: true },
  { to: '/herd', label: 'Herd', hi: 'पशु', short: ['Herd', 'पशु'], icon: <CowIcon />, primary: true },
  { to: '/reminders', label: 'Reminders', hi: 'याद-दिहानी', short: ['Reminders', 'याद'], icon: <Bell className="size-5" />, primary: true },
  { to: '/planner', label: 'Vaccine & breeding', hi: 'टीका और गर्भ', icon: <CalendarHeart className="size-5" /> },
  { to: '/ration', label: 'Ration', hi: 'आहार', icon: <Sprout className="size-5" /> },
  { to: '/earnings', label: 'Earnings', hi: 'कमाई', icon: <IndianRupee className="size-5" /> },
  { to: '/knowledge', label: 'Knowledge', hi: 'जानकारी', icon: <BookOpen className="size-5" /> },
  { to: '/agent', label: 'Agent logs', hi: 'एजेंट लॉग', icon: <Workflow className="size-5" /> },
  { to: '/evals', label: 'Evaluation', hi: 'मूल्यांकन', icon: <FlaskConical className="size-5" /> },
  { to: '/settings', label: 'Settings', hi: 'सेटिंग्स', icon: <Settings className="size-5" /> },
]

function CowIcon() {
  return (
    <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M5 6 3 4M19 6l2-2" />
      <path d="M6 7h12l-1 5v4a4 4 0 0 1-4 4h-2a4 4 0 0 1-4-4v-4z" />
      <path d="M9.5 16h.01M14.5 16h.01" />
    </svg>
  )
}

function NavLinks({ items, onNavigate }: { items: NavItem[]; onNavigate?: () => void }) {
  const t = useT()
  return (
    <ul className="space-y-1">
      {items.map((n) => (
        <li key={n.to}>
          <NavLink
            to={n.to}
            end={n.to === '/'}
            onClick={onNavigate}
            className={({ isActive }) =>
              clsx(
                'flex min-h-10 items-center gap-3 rounded-lg px-3 text-sm transition-colors',
                isActive ? 'bg-accent-soft font-medium text-ink' : 'text-ink-2 hover:bg-surface-2 hover:text-ink',
              )
            }
          >
            <span aria-hidden>{n.icon}</span>
            <span className="flex-1">{t(n.label, n.hi)}</span>
          </NavLink>
        </li>
      ))}
    </ul>
  )
}

export function Layout() {
  const { farmer, logout } = useAuth()
  const t = useT()
  const [drawer, setDrawer] = useState(false)
  const loc = useLocation()
  const isChat = loc.pathname.startsWith('/chat')

  return (
    <div className="flex min-h-full">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-surface focus:p-2">
        {t('Skip to content', 'मुख्य भाग पर जाएँ')}
      </a>
      {/* desktop sidebar */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-line bg-surface lg:flex">
        <Brand />
        <nav aria-label={t('Main', 'मुख्य')} className="flex-1 overflow-y-auto px-3 py-2">
          <NavLinks items={NAV} />
        </nav>
        <FarmerFooter name={farmer?.name} village={farmer?.village} onLogout={logout} />
      </aside>

      {/* mobile drawer */}
      {drawer && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label={t('Menu', 'मेन्यू')}>
          <div className="absolute inset-0 bg-black/40" onClick={() => setDrawer(false)} />
          <div className="absolute inset-y-0 left-0 flex w-72 flex-col bg-surface">
            <div className="flex items-center justify-between pr-2">
              <Brand />
              <button className="rounded-lg p-2 text-ink-2 hover:bg-surface-2" onClick={() => setDrawer(false)} aria-label={t('Close menu', 'मेन्यू बंद करें')}>
                <X className="size-5" />
              </button>
            </div>
            <nav aria-label={t('Main', 'मुख्य')} className="flex-1 overflow-y-auto px-3 py-2">
              <NavLinks items={NAV} onNavigate={() => setDrawer(false)} />
            </nav>
            <FarmerFooter name={farmer?.name} village={farmer?.village} onLogout={logout} />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-line bg-surface/95 px-3 backdrop-blur lg:hidden">
          <button className="rounded-lg p-2 text-ink-2 hover:bg-surface-2" onClick={() => setDrawer(true)} aria-label={t('Open menu', 'मेन्यू खोलें')}>
            <Menu className="size-5" />
          </button>
          <span className="font-semibold text-ink">Saathi</span>
          <span className="ml-auto truncate text-sm text-ink-2">{farmer?.name}</span>
        </header>
        <main id="main" className={clsx('mx-auto w-full max-w-6xl flex-1 px-4 pb-24 pt-5 sm:px-6 lg:pb-10', isChat && 'pb-4 lg:pb-4')}>
          <Outlet />
        </main>
        {/* mobile bottom nav */}
        {!isChat && (
          <nav aria-label={t('Quick', 'जल्दी')} className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-line bg-surface lg:hidden">
            {NAV.filter((n) => n.primary).map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.to === '/'}
                className={({ isActive }) =>
                  clsx('flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px]', isActive ? 'text-accent' : 'text-ink-2')
                }
              >
                {n.icon}
                <span>{n.short ? t(...n.short) : t(n.label, n.hi)}</span>
              </NavLink>
            ))}
            <button className="flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] text-ink-2" onClick={() => setDrawer(true)}>
              <BarChart3 className="size-5" />
              <span>{t('More', 'और')}</span>
            </button>
          </nav>
        )}
      </div>
    </div>
  )
}

function Brand() {
  const t = useT()
  return (
    <div className="flex items-center gap-2 px-5 py-4">
      <img src="/favicon.svg" alt="" className="size-8" />
      <div>
        <div className="font-semibold leading-tight text-ink">Saathi</div>
        <div className="text-xs text-ink-2">{t('Dairy helper', 'डेयरी सहायक')}</div>
      </div>
    </div>
  )
}

function FarmerFooter({ name, village, onLogout }: { name?: string; village?: string | null; onLogout: () => void }) {
  const t = useT()
  return (
    <div className="flex items-center gap-2 border-t border-line px-4 py-3">
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-medium text-ink">{name}</div>
        {village && <div className="truncate text-xs text-ink-2">{village}</div>}
      </div>
      <button onClick={onLogout} className="rounded-lg p-2 text-ink-2 hover:bg-surface-2 hover:text-ink" aria-label={t('Log out', 'लॉग आउट')} title={t('Log out', 'लॉग आउट')}>
        <LogOut className="size-4" />
      </button>
    </div>
  )
}
