import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Button, Field, FormError, Input, Select } from '../components/ui'
import { useAuth } from '../lib/auth'
import { useT } from '../lib/i18n'
import { LANG_OPTIONS } from '../lib/lang'
import { validateLogin } from '../lib/validation'

export default function LoginPage({ mode }: { mode: 'login' | 'register' }) {
  const { status, login, register, lang, setLang } = useAuth()
  const t = useT()
  const nav = useNavigate()
  const loc = useLocation()
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [village, setVillage] = useState('')
  const [district, setDistrict] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [submitError, setSubmitError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  if (status === 'signed_in') return <Navigate to={(loc.state as { from?: string } | null)?.from ?? '/'} replace />

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    const errs = validateLogin(phone, password, mode, name)
    setErrors(errs)
    setSubmitError(null)
    if (Object.keys(errs).length) return
    setBusy(true)
    try {
      if (mode === 'login') await login(phone, password)
      else await register({ phone, password, name: name.trim(), village: village.trim() || null, district: district.trim() || null, language: lang })
      nav((loc.state as { from?: string } | null)?.from ?? '/', { replace: true })
    } catch (err) {
      setSubmitError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-full items-center justify-center bg-page px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-3">
          <img src="/favicon.svg" alt="" className="size-11" />
          <div className="flex-1">
            <h1 className="text-xl font-semibold text-ink">Saathi</h1>
            <p className="text-sm text-ink-2">{t('Your dairy helper', 'आपका डेयरी सहायक')}</p>
          </div>
          <div role="group" aria-label="Language / भाषा" className="flex rounded-lg border border-line bg-surface p-0.5 text-sm">
            {LANG_OPTIONS.map((o) => (
              <button
                key={o.value}
                type="button"
                lang={o.value}
                aria-pressed={lang === o.value}
                onClick={() => setLang(o.value)}
                className={lang === o.value ? 'rounded-md bg-accent-soft px-2.5 py-1 font-medium text-ink' : 'rounded-md px-2.5 py-1 text-ink-2 hover:text-ink'}
              >
                {o.label}
              </button>
            ))}
          </div>
        </div>
        <form onSubmit={onSubmit} noValidate className="space-y-4 rounded-2xl border border-line bg-surface p-5">
          <h2 className="text-lg font-semibold text-ink">{mode === 'login' ? t('Log in', 'लॉगिन करें') : t('Create a new account', 'नया खाता बनाएँ')}</h2>
          {mode === 'register' && (
            <Field label={t('Name', 'नाम')} htmlFor="name" error={errors.name}>
              <Input id="name" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" aria-invalid={!!errors.name} maxLength={120} />
            </Field>
          )}
          <Field label={t('Mobile number', 'मोबाइल नंबर')} htmlFor="phone" error={errors.phone}>
            <Input
              id="phone"
              inputMode="numeric"
              autoComplete="tel-national"
              placeholder="98xxxxxxxx"
              value={phone}
              onChange={(e) => setPhone(e.target.value.replace(/\D/g, '').slice(0, 10))}
              aria-invalid={!!errors.phone}
            />
          </Field>
          <Field label={t('Password', 'पासवर्ड')} htmlFor="password" error={errors.password} hint={mode === 'register' ? t('At least 8 characters', 'कम से कम 8 अक्षर') : undefined}>
            <Input
              id="password"
              type="password"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={!!errors.password}
              maxLength={128}
            />
          </Field>
          {mode === 'register' && (
            <>
              <div className="grid grid-cols-2 gap-3">
                <Field label={t('Village', 'गाँव')} htmlFor="village">
                  <Input id="village" value={village} onChange={(e) => setVillage(e.target.value)} maxLength={120} />
                </Field>
                <Field label={t('District', 'ज़िला')} htmlFor="district">
                  <Input id="district" value={district} onChange={(e) => setDistrict(e.target.value)} maxLength={120} />
                </Field>
              </div>
              <Field label={t('Language', 'भाषा')} htmlFor="language" hint={t('Screens and Saathi’s replies will be in this language.', 'स्क्रीन और साथी के जवाब इसी भाषा में होंगे।')}>
                <Select id="language" value={lang} onChange={(e) => setLang(e.target.value === 'hi' ? 'hi' : 'en')}>
                  {LANG_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              </Field>
            </>
          )}
          <FormError error={submitError} />
          <Button type="submit" loading={busy} className="w-full">
            {mode === 'login' ? t('Log in', 'लॉगिन') : t('Register', 'खाता बनाएँ')}
          </Button>
          <p className="text-center text-sm text-ink-2">
            {mode === 'login' ? (
              <>
                {t('New here?', 'नए हैं?')}{' '}
                <Link to="/register" className="text-accent underline">
                  {t('Register', 'खाता बनाएँ')}
                </Link>
              </>
            ) : (
              <>
                {t('Already have an account?', 'खाता है?')}{' '}
                <Link to="/login" className="text-accent underline">
                  {t('Log in', 'लॉगिन')}
                </Link>
              </>
            )}
          </p>
        </form>
        {mode === 'login' && (
          <p className="mt-4 text-center text-xs text-ink-2">
            {t('Local demo: phone', 'लोकल डेमो: फ़ोन')} <span className="tabular">9000000001</span>,{' '}
            {t('password from', 'पासवर्ड')} <code>DEMO_PASSWORD</code> {t('in your', '—')} <code>.env</code> {t('(see README).', '(README देखें)।')}
          </p>
        )}
      </div>
    </div>
  )
}
