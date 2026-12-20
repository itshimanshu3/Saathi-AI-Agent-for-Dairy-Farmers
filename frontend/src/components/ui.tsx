import { clsx } from 'clsx'
import { AlertTriangle, CircleAlert, CircleCheck, Eye, Inbox, Loader2, RefreshCw, Siren, Stethoscope } from 'lucide-react'
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from 'react'
import { ApiError } from '../lib/api'
import { urgencyLabel } from '../lib/format'
import { currentLang, tr } from '../lib/lang'

/** Shared components follow the screen language of the page that renders them. */
const t = (en: string, hi: string) => tr(currentLang(), en, hi)

export function Card({ title, action, children, className, bodyClassName }: {
  title?: ReactNode
  action?: ReactNode
  children: ReactNode
  className?: string
  bodyClassName?: string
}) {
  return (
    <section className={clsx('min-w-0 rounded-xl border border-line bg-surface shadow-[0_1px_2px_rgba(0,0,0,0.04)]', className)}>
      {(title || action) && (
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          {title && <h2 className="text-sm font-semibold text-ink">{title}</h2>}
          {action}
        </header>
      )}
      <div className={clsx('p-4', bodyClassName)}>{children}</div>
    </section>
  )
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold text-ink sm:text-2xl">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-ink-2">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'

export function Button({ variant = 'primary', loading, className, children, disabled, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant
  loading?: boolean
}) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={clsx(
        'inline-flex min-h-10 items-center justify-center gap-2 rounded-lg px-4 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-60',
        variant === 'primary' && 'bg-accent text-on-accent hover:bg-accent-hover',
        variant === 'secondary' && 'border border-line bg-surface text-ink hover:bg-surface-2',
        variant === 'ghost' && 'text-ink-2 hover:bg-surface-2 hover:text-ink',
        variant === 'danger' && 'bg-critical text-white hover:opacity-90',
        className,
      )}
    >
      {loading && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 py-10 text-sm text-ink-2">
      <Loader2 className="size-5 animate-spin" aria-hidden />
      <span>{label ?? t('Loading…', 'लोड हो रहा है…')}</span>
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={clsx('animate-pulse rounded-md bg-surface-2', className)} />
}

export function EmptyState({ title, hint, action, icon }: { title: string; hint?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-4 py-10 text-center">
      <div className="text-ink-2">{icon ?? <Inbox className="size-8" aria-hidden />}</div>
      <p className="font-medium text-ink">{title}</p>
      {hint && <p className="max-w-sm text-sm text-ink-2">{hint}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

export function ErrorState({ error, onRetry, compact }: { error: unknown; onRetry?: () => void; compact?: boolean }) {
  const msg = error instanceof ApiError ? error.message : error instanceof Error ? error.message : t('Something went wrong.', 'कुछ गड़बड़ हो गई।')
  return (
    <div role="alert" className={clsx('flex flex-col items-center gap-2 text-center', compact ? 'py-4' : 'py-10')}>
      <CircleAlert className="size-7 text-critical" aria-hidden />
      <p className="font-medium text-ink">{t('Could not load the data', 'डेटा लोड नहीं हो पाया')}</p>
      <p className="max-w-md text-sm text-ink-2">{msg}</p>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry} className="mt-1">
          <RefreshCw className="size-4" aria-hidden /> {t('Retry', 'फिर कोशिश करें')}
        </Button>
      )}
    </div>
  )
}

export function Badge({ children, tone = 'neutral', className }: {
  children: ReactNode
  tone?: 'neutral' | 'good' | 'warning' | 'serious' | 'critical' | 'accent'
  className?: string
}) {
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium text-ink',
        tone === 'neutral' && 'bg-surface-2',
        tone === 'good' && 'bg-good-soft',
        tone === 'warning' && 'bg-warning-soft',
        tone === 'serious' && 'bg-serious-soft',
        tone === 'critical' && 'bg-critical-soft',
        tone === 'accent' && 'bg-accent-soft',
        className,
      )}
    >
      {children}
    </span>
  )
}

/** Urgency is a status: colour + icon + words, never colour alone. */
export function UrgencyBadge({ level, showHint }: { level: string | null | undefined; showHint?: boolean }) {
  if (!level) return null
  const meta = urgencyLabel(level)
  const tone = level === 'emergency' ? 'critical' : level === 'vet_24h' ? 'serious' : 'warning'
  const Icon = level === 'emergency' ? Siren : level === 'vet_24h' ? Stethoscope : Eye
  const color = level === 'emergency' ? 'text-critical' : level === 'vet_24h' ? 'text-serious' : 'text-warning'
  return (
    <Badge tone={tone}>
      <Icon className={clsx('size-3.5', color)} aria-hidden />
      {meta.label}
      {showHint && meta.hint && <span className="font-normal text-ink-2">· {meta.hint}</span>}
    </Badge>
  )
}

export function StatusDot({ tone }: { tone: 'good' | 'warning' | 'serious' | 'critical' }) {
  const Icon = tone === 'good' ? CircleCheck : tone === 'critical' ? CircleAlert : AlertTriangle
  const color = { good: 'text-good', warning: 'text-warning', serious: 'text-serious', critical: 'text-critical' }[tone]
  return <Icon className={clsx('size-4 shrink-0', color)} aria-hidden />
}

export function StatTile({ label, value, sub, icon }: { label: string; value: ReactNode; sub?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <div className="flex items-center justify-between gap-2 text-sm text-ink-2">
        <span>{label}</span>
        {icon}
      </div>
      <div className="mt-2 text-2xl font-semibold text-ink">{value}</div>
      {sub && <div className="mt-1 text-xs text-ink-2">{sub}</div>}
    </div>
  )
}

const fieldCls =
  'w-full min-h-10 rounded-lg border border-line bg-surface px-3 text-sm text-ink placeholder:text-ink-2/70 focus:border-accent focus:outline-none aria-[invalid=true]:border-critical'

export function Field({ label, hint, error, children, htmlFor }: { label: string; hint?: string; error?: string | null; children: ReactNode; htmlFor: string }) {
  return (
    <div className="space-y-1">
      <label htmlFor={htmlFor} className="block text-sm font-medium text-ink">
        {label}
      </label>
      {children}
      {error ? (
        <p className="text-xs text-critical" role="alert">
          {error}
        </p>
      ) : (
        hint && <p className="text-xs text-ink-2">{hint}</p>
      )}
    </div>
  )
}

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={clsx(fieldCls, props.className)} />
}

export function Select(props: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={clsx(fieldCls, props.className)} />
}

export function FormError({ error }: { error: unknown }) {
  if (!error) return null
  const msg = error instanceof Error ? error.message : String(error)
  return (
    <p role="alert" className="rounded-lg bg-critical-soft px-3 py-2 text-sm text-ink">
      {msg}
    </p>
  )
}

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: { value: T; label: ReactNode }[] }) {
  return (
    <div role="tablist" className="inline-flex rounded-lg border border-line bg-surface p-1">
      {items.map((it) => (
        <button
          key={it.value}
          role="tab"
          aria-selected={value === it.value}
          onClick={() => onChange(it.value)}
          className={clsx(
            'min-h-9 rounded-md px-3 text-sm font-medium transition-colors',
            value === it.value ? 'bg-accent-soft text-ink' : 'text-ink-2 hover:text-ink',
          )}
        >
          {it.label}
        </button>
      ))}
    </div>
  )
}

export function Modal({ open, title, onClose, children }: { open: boolean; title: string; onClose: () => void; children: ReactNode }) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-2xl border border-line bg-surface p-5 sm:max-w-lg sm:rounded-2xl"
        onMouseDown={(e) => e.stopPropagation()}
        onKeyDown={(e) => e.key === 'Escape' && onClose()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-ink">{title}</h2>
          <Button variant="ghost" onClick={onClose} aria-label={t('Close', 'बंद करें')} className="min-h-8 px-2">
            ✕
          </Button>
        </div>
        {children}
      </div>
    </div>
  )
}
