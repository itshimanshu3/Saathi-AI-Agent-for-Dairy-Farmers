import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy, Send, Unlink } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Badge, Button, Card, ErrorState, Field, FormError, Input, PageHeader, Select, Skeleton, StatusDot } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useT } from '../lib/i18n'
import { LANG_OPTIONS, normLang } from '../lib/lang'
import type { Farmer, SystemStatus } from '../lib/types'

export default function SettingsPage() {
  const t = useT()
  return (
    <div className="space-y-5">
      <PageHeader title={t('Settings', 'सेटिंग्स')} />
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <ProfileCard />
        <PricingCard />
        <TelegramCard />
        <WhatsAppCard />
        <DigestCard />
      </div>
      <StatusCard />
    </div>
  )
}

function useFarmerSave(path: string) {
  const { farmer, setFarmer } = useAuth()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Farmer>(path, { method: 'PUT', body }),
    onSuccess: (f) => {
      const languageChanged = !!farmer && normLang(f?.language) !== normLang(farmer.language)
      if (f && typeof f === 'object' && 'id' in f) setFarmer(f)
      // a new language changes text the server writes too (reminders, alerts, digest), so re-read everything
      if (languageChanged) qc.invalidateQueries()
      else for (const k of ['dashboard', 'earnings', 'weather']) qc.invalidateQueries({ queryKey: [k] })
    },
  })
}

function ProfileCard() {
  const { farmer } = useAuth()
  const save = useFarmerSave('/settings/profile')
  if (!farmer) return <Skeleton className="h-80" />
  // re-key on every saved change so the form starts from the server's values
  return <ProfileForm key={JSON.stringify(farmer)} farmer={farmer} save={save} />
}

type SaveMutation = ReturnType<typeof useFarmerSave>

function ProfileForm({ farmer, save }: { farmer: Farmer; save: SaveMutation }) {
  const t = useT()
  const [f, setF] = useState(() => ({
    name: farmer.name,
    village: farmer.village ?? '',
    district: farmer.district ?? '',
    language: normLang(farmer.language) as string,
    latitude: farmer.latitude?.toString() ?? '',
    longitude: farmer.longitude?.toString() ?? '',
    weather_scenario: farmer.weather_scenario as string,
  }))
  const [err, setErr] = useState<string | null>(null)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    const lat = f.latitude ? Number(f.latitude) : null
    const lon = f.longitude ? Number(f.longitude) : null
    if (f.name.trim().length < 2) return setErr(t('Enter a name.', 'नाम लिखें।'))
    if (lat != null && (!Number.isFinite(lat) || lat < 6 || lat > 38)) return setErr(t('Latitude in India is between 6 and 38.', 'भारत में अक्षांश 6–38 के बीच है।'))
    if (lon != null && (!Number.isFinite(lon) || lon < 68 || lon > 98)) return setErr(t('Longitude in India is between 68 and 98.', 'भारत में देशांतर 68–98 के बीच है।'))
    setErr(null)
    save.mutate({ name: f.name.trim(), village: f.village.trim() || null, district: f.district.trim() || null, language: f.language, latitude: lat, longitude: lon, weather_scenario: f.weather_scenario })
  }

  return (
    <Card title={t('Profile & language', 'प्रोफ़ाइल और भाषा')}>
      <form onSubmit={onSubmit} noValidate className="space-y-3">
        <Field label={t('Name', 'नाम')} htmlFor="s-name">
          <Input id="s-name" value={f.name} onChange={set('name')} maxLength={120} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t('Village', 'गाँव')} htmlFor="s-village">
            <Input id="s-village" value={f.village} onChange={set('village')} maxLength={120} />
          </Field>
          <Field label={t('District', 'ज़िला')} htmlFor="s-district">
            <Input id="s-district" value={f.district} onChange={set('district')} maxLength={120} />
          </Field>
          <Field label={t('Latitude', 'अक्षांश')} htmlFor="s-lat" hint={t('For the weather', 'मौसम के लिए')}>
            <Input id="s-lat" inputMode="decimal" value={f.latitude} onChange={set('latitude')} />
          </Field>
          <Field label={t('Longitude', 'देशांतर')} htmlFor="s-lon">
            <Input id="s-lon" inputMode="decimal" value={f.longitude} onChange={set('longitude')} />
          </Field>
        </div>
        <Field
          label={t('Language', 'भाषा')}
          htmlFor="s-lang"
          hint={t('Screens, chat replies, reminders and the morning digest use this language.', 'स्क्रीन, चैट के जवाब, याद-दिहानी और सुबह की खबर इसी भाषा में होंगे।')}
        >
          <Select id="s-lang" value={f.language} onChange={set('language')}>
            {LANG_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t('Demo weather (mock provider only)', 'डेमो मौसम (सिर्फ़ नकली मौसम के लिए)')} htmlFor="s-weather" hint={t('Heatwave lets you see heat-stress alerts in winter.', '"लू" चुनें तो सर्दी में भी गर्मी के तनाव वाले अलर्ट दिखेंगे।')}>
          <Select id="s-weather" value={f.weather_scenario} onChange={set('weather_scenario')}>
            <option value="seasonal">{t('Seasonal (Betul climate normals)', 'मौसम के हिसाब से (बैतूल का सामान्य मौसम)')}</option>
            <option value="heatwave">{t('Heatwave', 'लू')}</option>
          </Select>
        </Field>
        <FormError error={err ?? save.error} />
        <Button type="submit" loading={save.isPending}>
          {t('Save', 'सेव करें')}
        </Button>
        {save.isSuccess && <span className="ml-3 text-xs text-success-text">{t('Saved ✓', 'सेव हो गया ✓')}</span>}
      </form>
    </Card>
  )
}

function PricingCard() {
  const { farmer } = useAuth()
  const save = useFarmerSave('/settings/pricing')
  if (!farmer) return <Skeleton className="h-60" />
  return <PricingForm key={`${farmer.milk_price_mode}-${farmer.price_per_kg_fat}-${farmer.price_per_kg_snf}-${farmer.flat_price_per_litre}`} farmer={farmer} save={save} />
}

function PricingForm({ farmer, save }: { farmer: Farmer; save: SaveMutation }) {
  const t = useT()
  const [mode, setMode] = useState<'fat_snf' | 'flat'>(farmer.milk_price_mode)
  const [fat, setFat] = useState(String(farmer.price_per_kg_fat))
  const [snf, setSnf] = useState(String(farmer.price_per_kg_snf))
  const [flat, setFlat] = useState(String(farmer.flat_price_per_litre))
  const [err, setErr] = useState<string | null>(null)
  function onSubmit(e: FormEvent) {
    e.preventDefault()
    const [a, b, c] = [Number(fat), Number(snf), Number(flat)]
    if (!(a >= 50 && a <= 2000) || !(b >= 20 && b <= 2000) || !(c >= 5 && c <= 500)) return setErr(t('Fat ₹50–2000/kg, SNF ₹20–2000/kg, flat ₹5–500/L.', 'फ़ैट ₹50–2000/किलो, SNF ₹20–2000/किलो, एक रेट ₹5–500/लीटर।'))
    setErr(null)
    save.mutate({ milk_price_mode: mode, price_per_kg_fat: a, price_per_kg_snf: b, flat_price_per_litre: c })
  }
  return (
    <Card title={t('Milk price (dairy rate card)', 'दूध का रेट (डेयरी रेट कार्ड)')}>
      <form onSubmit={onSubmit} noValidate className="space-y-3">
        <Field label={t('Pricing', 'रेट का तरीका')} htmlFor="p-mode">
          <Select id="p-mode" value={mode} onChange={(e) => setMode(e.target.value as 'fat_snf' | 'flat')}>
            <option value="fat_snf">{t('Fat + SNF (two-axis, like most cooperatives)', 'फ़ैट + SNF (ज़्यादातर सहकारी समितियों जैसा)')}</option>
            <option value="flat">{t('Flat ₹ per litre', 'एक रेट ₹ प्रति लीटर')}</option>
          </Select>
        </Field>
        <div className="grid grid-cols-3 gap-3">
          <Field label={t('₹ / kg fat', '₹ / किलो फ़ैट')} htmlFor="p-fat">
            <Input id="p-fat" type="number" value={fat} onChange={(e) => setFat(e.target.value)} disabled={mode === 'flat'} />
          </Field>
          <Field label={t('₹ / kg SNF', '₹ / किलो SNF')} htmlFor="p-snf">
            <Input id="p-snf" type="number" value={snf} onChange={(e) => setSnf(e.target.value)} disabled={mode === 'flat'} />
          </Field>
          <Field label={t('₹ / litre', '₹ / लीटर')} htmlFor="p-flat">
            <Input id="p-flat" type="number" value={flat} onChange={(e) => setFlat(e.target.value)} disabled={mode === 'fat_snf'} />
          </Field>
        </div>
        <p className="text-xs text-ink-2">
          {t(
            "Records without a fat test use typical values (cow 4.0%, buffalo 6.5%). Check against your dairy's rate card.",
            'जिन रिकॉर्ड में फ़ैट जाँच नहीं है, उनमें आम मान लिया जाता है (गाय 4.0%, भैंस 6.5%)। अपनी डेयरी के रेट कार्ड से मिला लें।',
          )}
        </p>
        <FormError error={err ?? save.error} />
        <Button type="submit" loading={save.isPending}>
          {t('Save', 'सेव करें')}
        </Button>
        {save.isSuccess && <span className="ml-3 text-xs text-success-text">{t('Saved ✓', 'सेव हो गया ✓')}</span>}
      </form>
    </Card>
  )
}

function TelegramCard() {
  const t = useT()
  const { farmer, setFarmer } = useAuth()
  const [code, setCode] = useState<{ code: string; instructions: string; bot_configured: boolean } | null>(null)
  const gen = useMutation({ mutationFn: () => api<{ code: string; instructions: string; bot_configured: boolean }>('/settings/telegram-code', { method: 'POST' }), onSuccess: setCode })
  const unlink = useMutation({
    mutationFn: () => api('/settings/telegram', { method: 'DELETE' }),
    onSuccess: () => farmer && setFarmer({ ...farmer, telegram_linked: false }),
  })
  return (
    <Card
      title={t('Telegram (voice notes & morning digest)', 'टेलीग्राम (वॉइस नोट और सुबह की खबर)')}
      action={farmer?.telegram_linked ? <Badge tone="good">{t('linked', 'जुड़ा है')}</Badge> : <Badge>{t('not linked', 'नहीं जुड़ा')}</Badge>}
    >
      <p className="text-sm text-ink-2">
        {t(
          'Talk to Saathi on Telegram — you can send voice notes too, and the 6 AM morning digest will arrive there.',
          'टेलीग्राम पर साथी से बात करें — वॉइस नोट भी भेज सकते हैं, और सुबह 6 बजे की खबर वहीं आएगी।',
        )}
      </p>
      {code && (
        <div className="mt-3 rounded-lg border border-line bg-surface-2 p-3">
          <div className="text-xs text-ink-2">{t('Link code (one-time)', 'जोड़ने का कोड (एक बार)')}</div>
          <div className="flex items-center gap-2">
            <span className="text-2xl font-semibold tracking-widest text-ink">{code.code}</span>
            <button onClick={() => navigator.clipboard?.writeText(`/link ${code.code}`)} className="rounded p-1 text-ink-2 hover:text-ink" aria-label={t('Copy link command', 'कमांड कॉपी करें')}>
              <Copy className="size-4" />
            </button>
          </div>
          <div className="mt-1 text-xs text-ink-2">{code.instructions}</div>
          {!code.bot_configured && (
            <p className="mt-2 flex items-start gap-1.5 text-xs text-ink">
              <StatusDot tone="warning" />{' '}
              {t(
                'The server has no TELEGRAM_BOT_TOKEN yet, so the bot is offline. See BLOCKERS.md to connect one.',
                'सर्वर में अभी TELEGRAM_BOT_TOKEN नहीं है, इसलिए बॉट बंद है। जोड़ने के लिए BLOCKERS.md देखें।',
              )}
            </p>
          )}
        </div>
      )}
      <div className="mt-3 flex gap-2">
        <Button variant="secondary" onClick={() => gen.mutate()} loading={gen.isPending}>
          <Send className="size-4" aria-hidden /> {t('Get link code', 'कोड पाएँ')}
        </Button>
        {farmer?.telegram_linked && (
          <Button variant="ghost" onClick={() => unlink.mutate()} loading={unlink.isPending}>
            <Unlink className="size-4" aria-hidden /> {t('Unlink', 'हटाएँ')}
          </Button>
        )}
      </div>
      <FormError error={gen.error ?? unlink.error} />
    </Card>
  )
}

function WhatsAppCard() {
  const t = useT()
  const { farmer, setFarmer } = useAuth()
  const q = useQuery({ queryKey: ['system-status'], queryFn: () => api<SystemStatus>('/system/status') })
  const unlink = useMutation({
    mutationFn: () => api('/settings/whatsapp', { method: 'DELETE' }),
    onSuccess: () => farmer && setFarmer({ ...farmer, whatsapp_linked: false }),
  })
  const wa = q.data?.whatsapp
  return (
    <Card
      title={t('WhatsApp (chat & morning digest)', 'व्हाट्सऐप (बातचीत और सुबह की खबर)')}
      action={farmer?.whatsapp_linked ? <Badge tone="good">{t('connected', 'जुड़ा है')}</Badge> : <Badge>{t('not connected', 'नहीं जुड़ा')}</Badge>}
    >
      <p className="text-sm text-ink-2">
        {t(
          `Message Saathi on WhatsApp from your registered number (${farmer?.phone ?? ''}). No code needed: Saathi knows you by your number. Questions that need a yes or no come with buttons.`,
          `अपने रजिस्टर्ड नंबर (${farmer?.phone ?? ''}) से व्हाट्सऐप पर साथी को संदेश भेजें। कोई कोड नहीं चाहिए: साथी आपको नंबर से पहचानता है। हाँ/नहीं वाले सवालों के साथ बटन आते हैं।`,
        )}
      </p>
      {wa?.display_number && (
        <div className="mt-3 rounded-lg border border-line bg-surface-2 p-3">
          <div className="text-xs text-ink-2">{t('Saathi WhatsApp number', 'साथी का व्हाट्सऐप नंबर')}</div>
          <div className="flex items-center gap-2">
            <span className="text-xl font-semibold tracking-wide text-ink">{wa.display_number}</span>
            <button onClick={() => navigator.clipboard?.writeText(wa.display_number ?? '')} className="rounded p-1 text-ink-2 hover:text-ink" aria-label={t('Copy number', 'नंबर कॉपी करें')}>
              <Copy className="size-4" />
            </button>
          </div>
        </div>
      )}
      <p className="mt-2 text-xs text-ink-2">
        {t(
          'The morning digest reaches WhatsApp only if you messaged Saathi there in the last 24 hours (a WhatsApp rule). It always appears here in the app.',
          'सुबह की खबर व्हाट्सऐप पर तभी आएगी जब आपने पिछले 24 घंटे में वहाँ साथी को संदेश भेजा हो (व्हाट्सऐप का नियम)। ऐप में यह हमेशा दिखेगी।',
        )}
      </p>
      {wa && !wa.configured && (
        <p className="mt-2 flex items-start gap-1.5 text-xs text-ink">
          <StatusDot tone="warning" />{' '}
          {t(
            `WhatsApp is not set up on the server yet (missing ${wa.missing.join(', ')}). See BLOCKERS.md B8.`,
            `सर्वर पर व्हाट्सऐप अभी चालू नहीं है (${wa.missing.join(', ')} नहीं है)। BLOCKERS.md B8 देखें।`,
          )}
        </p>
      )}
      {farmer?.whatsapp_linked && (
        <div className="mt-3 flex gap-2">
          <Button variant="ghost" onClick={() => unlink.mutate()} loading={unlink.isPending}>
            <Unlink className="size-4" aria-hidden /> {t('Disconnect', 'हटाएँ')}
          </Button>
        </div>
      )}
      <FormError error={unlink.error} />
    </Card>
  )
}

function DigestCard() {
  const t = useT()
  const qc = useQueryClient()
  const run = useMutation({
    mutationFn: () => api<{ skipped: boolean; text?: string; delivered?: string[]; reason?: string; drops?: string[] }>('/digest/run?force=true', { method: 'POST' }),
    onSuccess: () => {
      for (const k of ['alerts', 'dashboard', 'chat-history', 'agent-runs']) qc.invalidateQueries({ queryKey: [k] })
    },
  })
  return (
    <Card title={t('Morning digest', 'सुबह की खबर')}>
      <p className="text-sm text-ink-2">
        {t(
          "Every day at 6 AM (India time) a short message in your language: milk drops, today's vaccines and heat, weather stress. Run it now to try it.",
          'रोज़ सुबह 6 बजे (भारत समय) आपकी भाषा में छोटा संदेश: दूध में गिरावट, आज के टीके/गर्मी, मौसम का तनाव। यहाँ से अभी चलाकर देखें।',
        )}
      </p>
      <Button className="mt-3" onClick={() => run.mutate()} loading={run.isPending}>
        {t('Run digest now', 'अभी चलाएँ')}
      </Button>
      <FormError error={run.error} />
      {run.data && (
        <div className="mt-3 space-y-1">
          {run.data.skipped ? (
            <p className="text-sm text-ink-2">
              {t('Skipped', 'नहीं चला')}: {run.data.reason === 'already sent today' ? t('already sent today', 'आज पहले ही भेजी जा चुकी') : run.data.reason}
            </p>
          ) : (
            <>
              <pre className="whitespace-pre-wrap rounded-lg bg-surface-2 p-3 font-sans text-sm text-ink">{run.data.text}</pre>
              <p className="text-xs text-ink-2">
                {t('Delivered to', 'कहाँ भेजी गई')}: {(run.data.delivered ?? []).join(', ') || t('in-app only', 'सिर्फ़ ऐप में')}
              </p>
            </>
          )}
        </div>
      )}
    </Card>
  )
}

function StatusCard() {
  const t = useT()
  const q = useQuery({ queryKey: ['system-status'], queryFn: () => api<SystemStatus>('/system/status') })
  if (q.isLoading) return <Skeleton className="h-40" />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const s = q.data!
  const rows: [string, boolean, string][] = [
    [
      t('Agent brain', 'एजेंट का दिमाग'),
      s.llm.provider === 'groq',
      s.llm.provider === 'groq'
        ? `Groq · ${s.llm.model}${s.llm.model.startsWith('openai/gpt-oss') ? ` · effort ${s.llm.effort}` : ''}`
        : t('Offline rule-based brain (put GROQ_API_KEY in .env and restart to use Groq)', 'ऑफ़लाइन नियम वाला दिमाग (Groq के लिए .env में GROQ_API_KEY डालें और ऐप दोबारा शुरू करें)'),
    ],
    [t('Knowledge index', 'जानकारी इंडेक्स'), !('error' in s.rag), 'error' in s.rag ? s.rag.error : `${s.rag.documents} docs · ${s.rag.chunks} chunks · ${s.rag.store} / ${s.rag.embedder}`],
    [
      t('Weather', 'मौसम'),
      s.weather.provider_setting !== 'mock' && !s.weather.last_live_error,
      s.weather.provider_setting === 'mock'
        ? t('Mock (demo) weather', 'नकली (डेमो) मौसम')
        : s.weather.last_live_error
          ? t(`Live provider failing: ${s.weather.last_live_error}`, `लाइव मौसम में दिक्कत: ${s.weather.last_live_error}`)
          : t('Open-Meteo live forecast', 'Open-Meteo लाइव पूर्वानुमान'),
    ],
    [t('Server speech-to-text', 'सर्वर पर आवाज़ से टेक्स्ट'), s.stt.available, s.stt.available ? s.stt.provider : `${t('Off', 'बंद')} — ${s.stt.browser_stt}`],
    [t('Image check model', 'फ़ोटो जाँच मॉडल'), s.image_model.available, s.image_model.available ? t('ONNX model loaded', 'ONNX मॉडल लोड है') : t('Not installed (honest "not available" reply)', 'इंस्टॉल नहीं ("उपलब्ध नहीं" जवाब मिलेगा)')],
    [t('Telegram bot', 'टेलीग्राम बॉट'), s.telegram.configured, s.telegram.configured ? t('Configured', 'चालू') : t('No bot token', 'बॉट टोकन नहीं')],
    ['WhatsApp', s.whatsapp.configured, s.whatsapp.configured ? t('Configured', 'चालू') : t(`Not configured (missing ${s.whatsapp.missing.join(', ')})`, `चालू नहीं (${s.whatsapp.missing.join(', ')} नहीं है)`)],
    [
      t('Scheduler', 'शेड्यूलर'),
      s.scheduler.running,
      s.scheduler.running ? t(`Next digest: ${s.scheduler.next_run}`, `अगली खबर: ${s.scheduler.next_run}`) : t(`Off (digest time ${s.scheduler.digest_time})`, `बंद (खबर का समय ${s.scheduler.digest_time})`),
    ],
  ]
  return (
    <Card title={t('System status', 'सिस्टम की स्थिति')} action={<Badge>{s.environment}</Badge>}>
      <ul className="divide-y divide-line text-sm">
        {rows.map(([k, ok, v]) => (
          <li key={k} className="flex items-start gap-2 py-2">
            <StatusDot tone={ok ? 'good' : 'warning'} />
            <span className="w-44 shrink-0 text-ink">{k}</span>
            <span className="text-ink-2">{v}</span>
          </li>
        ))}
      </ul>
    </Card>
  )
}
