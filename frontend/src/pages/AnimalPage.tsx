import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { MilkChart } from '../components/charts'
import { Badge, Button, Card, EmptyState, ErrorState, Field, FormError, Input, PageHeader, Select, Skeleton, StatusDot, Tabs, UrgencyBadge } from '../components/ui'
import { api, ApiError } from '../lib/api'
import { animalName, breedingLabel, breedingNote, fmtDate, fmtLitres, fmtPct, localName, relativeDay, sessionLabel, speciesLabel, statusLabel, symptomLabel, vaccineStatusLabel } from '../lib/format'
import { useToday } from '../lib/hooks'
import { useT } from '../lib/i18n'
import type { AnimalDetail, MilkResponse, VaccineDue } from '../lib/types'
import { validateMilk } from '../lib/validation'

export default function AnimalPage() {
  const t = useT()
  const { id } = useParams()
  const animalId = Number(id)
  const animal = useQuery({ queryKey: ['animal', animalId], queryFn: () => api<AnimalDetail>(`/animals/${animalId}`), enabled: Number.isFinite(animalId) })
  const milk = useQuery({ queryKey: ['milk', animalId], queryFn: () => api<MilkResponse>(`/animals/${animalId}/milk?days=60`), enabled: Number.isFinite(animalId) })
  const [tab, setTab] = useState<'milk' | 'health' | 'breeding' | 'vaccines'>('milk')

  if (animal.isLoading) return <div className="space-y-4"><Skeleton className="h-8 w-48" /><Skeleton className="h-72" /></div>
  if (animal.isError) {
    if (animal.error instanceof ApiError && animal.error.status === 404) return (
        <EmptyState
          title={t('Animal not found', 'पशु नहीं मिला')}
          hint={t('This animal does not exist or is not yours.', 'यह पशु मौजूद नहीं है या आपका नहीं है।')}
          action={<Link to="/herd" className="text-accent underline">{t('Back to herd', 'पशुओं पर वापस')}</Link>}
        />
      )
    return <ErrorState error={animal.error} onRetry={() => animal.refetch()} />
  }
  const a = animal.data as AnimalDetail
  return (
    <div className="space-y-5">
      <Link to="/herd" className="inline-flex items-center gap-1 text-sm text-ink-2 hover:text-ink">
        <ArrowLeft className="size-4" aria-hidden /> {t('Herd', 'पशु')}
      </Link>
      <PageHeader
        title={animalName(a)}
        subtitle={`${speciesLabel(a.species)} · ${a.breed} · ${a.age_years != null ? t(`${a.age_years} yrs · `, `${a.age_years} साल · `) : ''}${t('Lactation', 'ब्यांत')} ${a.lactation_number} · ${t('Tag', 'टैग')} ${a.tag_id}`}
        actions={<Badge tone={a.status === 'milking' ? 'accent' : 'neutral'}>{statusLabel(a.status)}</Badge>}
      />

      {a.yield_check?.flagged && (
        <div className="flex items-start gap-2 rounded-xl border border-line bg-critical-soft px-4 py-3 text-sm text-ink" role="alert">
          <StatusDot tone="critical" />
          <span>
            {t(
              `Milk ${fmtPct(a.yield_check.drop_pct)} lower: recent ${fmtLitres(a.yield_check.recent)} vs usual ${fmtLitres(a.yield_check.baseline)} (${a.yield_check.days_low} days). Check feed, fever and udder; if needed`,
              `दूध ${fmtPct(a.yield_check.drop_pct)} कम: अभी ${fmtLitres(a.yield_check.recent)}, आम तौर पर ${fmtLitres(a.yield_check.baseline)} (${a.yield_check.days_low} दिन)। चारा, बुखार और थन जाँचें; ज़रूरत हो तो`,
            )}{' '}
            <Link to="/chat" className="underline">
              {t('ask Saathi', 'साथी से पूछें')}
            </Link>
            .
          </span>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Mini label={t('Today', 'आज')} value={fmtLitres(a.milk_today)} />
        <Mini label={t('Yesterday', 'कल')} value={fmtLitres(a.milk_yesterday)} />
        <Mini label={t('7-day avg', '7 दिन का औसत')} value={fmtLitres(a.milk_avg_7d)} />
        <Mini label={t('Breeding', 'गर्भ')} value={a.breeding?.state ? breedingLabel(a.breeding.state) : '—'} />
      </div>

      <Tabs
        value={tab}
        onChange={setTab}
        items={[
          { value: 'milk', label: t('Milk', 'दूध') },
          { value: 'health', label: `${t('Health', 'सेहत')}${a.open_health_cases.length ? ` (${a.open_health_cases.length})` : ''}` },
          { value: 'breeding', label: t('Breeding', 'गर्भ') },
          { value: 'vaccines', label: t('Vaccines', 'टीके') },
        ]}
      />

      {tab === 'milk' && <MilkTab animalId={a.id} milk={milk} />}
      {tab === 'health' && <HealthTab a={a} />}
      {tab === 'breeding' && <BreedingTab a={a} />}
      {tab === 'vaccines' && <VaccinesTab a={a} />}

      <DangerZone a={a} />
    </div>
  )
}

function Mini({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-line bg-surface p-3">
      <div className="text-xs text-ink-2">{label}</div>
      <div className="mt-1 truncate text-base font-semibold text-ink">{value}</div>
    </div>
  )
}

function useInvalidateAnimal(animalId: number) {
  const qc = useQueryClient()
  return () => {
    for (const k of [['animal', animalId], ['milk', animalId], ['animals'], ['dashboard'], ['reminders']]) qc.invalidateQueries({ queryKey: k })
  }
}

function MilkTab({ animalId, milk }: { animalId: number; milk: ReturnType<typeof useQuery<MilkResponse>> }) {
  const t = useT()
  const today = useToday()
  const invalidate = useInvalidateAnimal(animalId)
  const [date, setDate] = useState(today)
  const [session, setSession] = useState<'morning' | 'evening'>('morning')
  const [litres, setLitres] = useState('')
  const [fat, setFat] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const add = useMutation({
    mutationFn: (body: Record<string, unknown>) => api(`/animals/${animalId}/milk`, { body }),
    onSuccess: () => {
      setLitres('')
      setFat('')
      invalidate()
    },
  })
  const del = useMutation({ mutationFn: (rid: number) => api(`/animals/${animalId}/milk/${rid}`, { method: 'DELETE' }), onSuccess: invalidate })

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    const errs = validateMilk(litres, date, today)
    const f = fat.trim() ? Number(fat) : null
    if (f != null && (!Number.isFinite(f) || f < 1 || f > 15)) errs.fat = t('Fat 1–15%.', 'फ़ैट 1–15%।')
    setErrors(errs)
    if (Object.keys(errs).length) return
    add.mutate({ date, session, litres: Number(litres), fat_pct: f })
  }

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
      <Card className="lg:col-span-2">
        {milk.isLoading ? (
          <Skeleton className="h-64" />
        ) : milk.isError ? (
          <ErrorState error={milk.error} onRetry={() => milk.refetch()} compact />
        ) : milk.data && milk.data.series.length ? (
          <MilkChart series={milk.data.series} forecast={milk.data.forecast.points} baseline={milk.data.yield_check?.baseline} fading={milk.isFetching} />
        ) : (
          <EmptyState title={t('No milk records', 'दूध का रिकॉर्ड नहीं')} hint={t('Add a record with the form or in chat.', 'फ़ॉर्म से या चैट से रिकॉर्ड जोड़ें।')} />
        )}
        {milk.data?.forecast.points.length ? (
          <p className="mt-2 text-xs text-ink-2">
            {milk.data.forecast.method === 'wood'
              ? t("Expected yield uses Wood's lactation curve fitted to this animal; it is an estimate, not a promise.", 'अनुमानित दूध इस पशु के ब्यांत वक्र (Wood) से है; यह अनुमान है, वादा नहीं।')
              : t('Expected yield uses a smoothed trend; it is an estimate, not a promise.', 'अनुमानित दूध पिछले रुझान से है; यह अनुमान है, वादा नहीं।')}
          </p>
        ) : null}
      </Card>
      <Card title={t('Add milk record', 'दूध लिखें')}>
        <form onSubmit={onSubmit} noValidate className="space-y-3">
          <Field label={t('Date', 'तारीख')} htmlFor="m-date" error={errors.date}>
            <Input id="m-date" type="date" max={today} value={date} onChange={(e) => setDate(e.target.value)} />
          </Field>
          <Field label={t('Session', 'समय')} htmlFor="m-session">
            <Select id="m-session" value={session} onChange={(e) => setSession(e.target.value as 'morning' | 'evening')}>
              <option value="morning">{sessionLabel('morning')}</option>
              <option value="evening">{sessionLabel('evening')}</option>
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t('Litres', 'लीटर')} htmlFor="m-litres" error={errors.litres}>
              <Input id="m-litres" type="number" step="0.1" min={0} max={60} inputMode="decimal" value={litres} onChange={(e) => setLitres(e.target.value)} aria-invalid={!!errors.litres} />
            </Field>
            <Field label={t('Fat % (optional)', 'फ़ैट % (ज़रूरी नहीं)')} htmlFor="m-fat" error={errors.fat}>
              <Input id="m-fat" type="number" step="0.1" min={1} max={15} inputMode="decimal" value={fat} onChange={(e) => setFat(e.target.value)} />
            </Field>
          </div>
          <FormError error={add.error} />
          <Button type="submit" loading={add.isPending} className="w-full">
            {t('Save', 'सेव करें')}
          </Button>
          {add.isSuccess && <p className="text-center text-xs text-success-text">{t('Saved ✓', 'सेव हो गया ✓')}</p>}
        </form>
      </Card>
      <Card title={t('Recent records', 'हाल के रिकॉर्ड')} className="lg:col-span-3" bodyClassName="p-0">
        {milk.data?.records.length ? (
          <div className="max-h-80 overflow-auto">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-surface-2 text-left text-xs text-ink-2">
                <tr>
                  <th className="px-4 py-2 font-medium">{t('Date', 'तारीख')}</th>
                  <th className="px-4 py-2 font-medium">{t('Session', 'समय')}</th>
                  <th className="px-4 py-2 text-right font-medium">{t('Litres', 'लीटर')}</th>
                  <th className="px-4 py-2 text-right font-medium">{t('Fat %', 'फ़ैट %')}</th>
                  <th className="px-4 py-2 font-medium">{t('Source', 'स्रोत')}</th>
                  <th className="px-4 py-2" />
                </tr>
              </thead>
              <tbody>
                {milk.data.records.map((r) => (
                  <tr key={r.id} className="border-t border-line">
                    <td className="px-4 py-1.5 text-ink">{fmtDate(r.date)}</td>
                    <td className="px-4 py-1.5 text-ink-2">{sessionLabel(r.session)}</td>
                    <td className="px-4 py-1.5 text-right text-ink tabular">{r.litres.toFixed(1)}</td>
                    <td className="px-4 py-1.5 text-right text-ink-2 tabular">{r.fat_pct?.toFixed(1) ?? '—'}</td>
                    <td className="px-4 py-1.5 text-xs text-ink-2">{r.source}</td>
                    <td className="px-2 py-1.5 text-right">
                      <button
                        onClick={() => window.confirm(t(`Delete ${r.litres} L record of ${fmtDate(r.date)}?`, `${fmtDate(r.date)} का ${r.litres} L रिकॉर्ड मिटाएँ?`)) && del.mutate(r.id)}
                        className="rounded p-1.5 text-ink-2 hover:bg-surface-2 hover:text-critical"
                        aria-label={t(`Delete record ${fmtDate(r.date)} ${r.session}`, `रिकॉर्ड मिटाएँ ${fmtDate(r.date)} ${sessionLabel(r.session)}`)}
                      >
                        <Trash2 className="size-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title={t('No records', 'कोई रिकॉर्ड नहीं')} />
        )}
      </Card>
    </div>
  )
}

function HealthTab({ a }: { a: AnimalDetail }) {
  const t = useT()
  const invalidate = useInvalidateAnimal(a.id)
  const resolve = useMutation({ mutationFn: (cid: number) => api(`/animals/${a.id}/health-cases/${cid}/resolve`, { method: 'POST' }), onSuccess: invalidate })
  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
      <Card title={t('Health cases (triage history)', 'बीमारी के केस (जाँच का इतिहास)')}>
        {a.health_cases.length ? (
          <ul className="divide-y divide-line">
            {a.health_cases.map((c) => (
              <li key={c.id} className="space-y-1 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <UrgencyBadge level={c.urgency} />
                  <span className="text-xs text-ink-2">{fmtDate(c.created_at, { withYear: true })}</span>
                  <Badge tone={c.status === 'open' ? 'serious' : 'neutral'}>{(c.status ?? 'open') === 'open' ? t('open', 'खुला') : t('recovered', 'ठीक हुआ')}</Badge>
                  {c.status === 'open' && (
                    <Button variant="secondary" className="ml-auto min-h-8 px-2.5 text-xs" onClick={() => resolve.mutate(c.id)} loading={resolve.isPending && resolve.variables === c.id}>
                      {t('Mark recovered', 'ठीक हो गया')}
                    </Button>
                  )}
                </div>
                <div className="text-sm text-ink">{c.symptoms.map((s) => symptomLabel(s)).join(', ')}</div>
                {c.advice && <p className="line-clamp-3 text-xs text-ink-2">{c.advice}</p>}
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title={t('No health cases', 'कोई बीमारी का केस नहीं')} hint={t('If the animal is unwell, tell Saathi in chat — it will ask a few questions and say how urgent it is.', 'तकलीफ़ हो तो चैट में बताएँ — साथी सवाल पूछकर बताएगा कि कितना ज़रूरी है।')} />
        )}
      </Card>
      <div className="space-y-5">
        <EventForm a={a} kinds={['treatment']} title={t('Treatment by vet (record)', 'डॉक्टर का इलाज (रिकॉर्ड)')} />
        <Card title={t('Treatments', 'इलाज')}>
          {a.treatments.length ? (
            <ul className="space-y-1 text-sm">
              {a.treatments.map((tr) => (
                <li key={tr.id} className="flex justify-between gap-2">
                  <span className="text-ink">{tr.condition ?? t('Treatment', 'इलाज')}</span>
                  <span className="text-ink-2">{fmtDate(tr.date)}{tr.treated_by ? ` · ${tr.treated_by}` : ''}</span>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title={t('No treatments recorded', 'कोई इलाज दर्ज नहीं')} />
          )}
        </Card>
      </div>
    </div>
  )
}

function BreedingTab({ a }: { a: AnimalDetail }) {
  const t = useT()
  const today = useToday()
  const b = a.breeding
  const rows: [string, string | null | undefined][] = b
    ? [
        [t('Last AI', 'पिछला AI'), b.last_ai_date],
        [t('Next heat', 'अगली गर्मी'), b.next_heat_date],
        [t('Pregnancy check', 'गाभिन जाँच'), b.pregnancy_check_date],
        [t('Dry-off', 'दूध सुखाना'), b.dry_off_date],
        [t('Expected calving', 'ब्याने की संभावित तारीख'), b.expected_calving_date],
      ]
    : []
  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
      <Card title={t('Breeding calendar', 'गर्भ कैलेंडर')}>
        {b ? (
          <>
            <dl className="divide-y divide-line text-sm">
              {rows.map(([k, v]) => (
                <div key={k} className="flex justify-between gap-2 py-2">
                  <dt className="text-ink-2">{k}</dt>
                  <dd className="text-right text-ink">
                    {fmtDate(v, { withYear: true })}
                    {v && <span className="ml-2 text-xs text-ink-2">{relativeDay(v, today)}</span>}
                  </dd>
                </div>
              ))}
              {b.days_in_milk != null && (
                <div className="flex justify-between py-2">
                  <dt className="text-ink-2">{t('Days in milk', 'दूध के दिन')}</dt>
                  <dd className="text-ink tabular">{b.days_in_milk}</dd>
                </div>
              )}
            </dl>
            {b.notes.length > 0 && (
              <ul className="mt-3 space-y-1 text-xs text-ink-2">
                {b.notes.map((n) => (
                  <li key={n} className="flex items-start gap-1.5">
                    <StatusDot tone={n.startsWith('repeat') ? 'serious' : 'warning'} />
                    {breedingNote(n)}
                  </li>
                ))}
              </ul>
            )}
          </>
        ) : (
          <EmptyState title={t('Breeding data not applicable', 'गर्भ की जानकारी लागू नहीं')} />
        )}
      </Card>
      <div className="space-y-5">
        <EventForm a={a} kinds={['heat', 'insemination', 'pregnancy', 'calving']} title={t('Record a breeding event', 'गर्भ से जुड़ी घटना दर्ज करें')} />
        <Card title={t('AI history', 'AI का इतिहास')}>
          {a.inseminations.length ? (
            <ul className="space-y-1 text-sm">
              {a.inseminations.map((i) => (
                <li key={i.id} className="flex justify-between gap-2">
                  <span className="text-ink">
                    {fmtDate(i.date, { withYear: true })} · {i.method}
                    {i.bull_or_semen ? ` · ${i.bull_or_semen}` : ''}
                  </span>
                  <Badge tone={i.pregnancy_result === 'positive' ? 'good' : 'neutral'}>{PREG_RESULT[i.pregnancy_result] ? t(...PREG_RESULT[i.pregnancy_result]) : i.pregnancy_result}</Badge>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title={t('No AI recorded', 'कोई AI दर्ज नहीं')} />
          )}
        </Card>
      </div>
    </div>
  )
}

const PREG_RESULT: Record<string, [string, string]> = {
  positive: ['pregnant', 'गाभिन'],
  negative: ['not pregnant', 'गाभिन नहीं'],
  pending: ['check pending', 'जाँच बाकी'],
}

const VAX_TONE: Record<VaccineDue['status'], 'critical' | 'warning' | 'neutral' | 'good'> = {
  overdue: 'critical',
  due_soon: 'warning',
  upcoming: 'neutral',
  done: 'good',
  not_applicable: 'neutral',
}

function VaccinesTab({ a }: { a: AnimalDetail }) {
  const t = useT()
  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
      <Card title={t('Vaccination plan', 'टीकों की योजना')} bodyClassName="p-0">
        <ul className="divide-y divide-line">
          {a.vaccine_plan
            .filter((v) => v.status !== 'not_applicable')
            .map((v) => (
              <li key={v.code} className="flex items-center gap-3 px-4 py-2.5">
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-ink">{localName(v)}</div>
                  <div className="text-xs text-ink-2">
                    {t('Due', 'तारीख')} {fmtDate(v.due_date, { withYear: true })} · {t('last', 'पिछला')} {fmtDate(v.last_given, { withYear: true })}
                  </div>
                </div>
                <Badge tone={VAX_TONE[v.status]}>{vaccineStatusLabel(v.status)}</Badge>
              </li>
            ))}
        </ul>
      </Card>
      <EventForm a={a} kinds={['vaccination']} title={t('Vaccine given? Record it', 'टीका लगा? दर्ज करें')} />
    </div>
  )
}

type EventKind = 'vaccination' | 'insemination' | 'heat' | 'calving' | 'pregnancy' | 'treatment'
const EVENT_LABELS: Record<EventKind, [string, string]> = {
  vaccination: ['Vaccination', 'टीका'],
  insemination: ['AI / insemination', 'AI / गर्भाधान'],
  heat: ['Heat seen', 'गर्मी दिखी'],
  calving: ['Calving', 'ब्याना'],
  pregnancy: ['Pregnancy check result', 'गाभिन जाँच का नतीजा'],
  treatment: ['Treatment', 'इलाज'],
}

const VACCINE_OPTIONS: [string, string, string][] = [
  ['FMD', 'FMD (foot and mouth)', 'खुरपका-मुंहपका (FMD)'],
  ['HS', 'HS (haemorrhagic septicaemia)', 'गलघोटू (HS)'],
  ['BQ', 'BQ (black quarter)', 'लंगड़ी (BQ)'],
  ['LSD', 'Lumpy skin disease (LSD)', 'लम्पी (LSD)'],
  ['BRU', 'Brucellosis', 'ब्रुसेलोसिस'],
  ['DEWORM', 'Deworming', 'पेट के कीड़ों की दवा'],
]

function EventForm({ a, kinds, title }: { a: AnimalDetail; kinds: EventKind[]; title: string }) {
  const t = useT()
  const today = useToday()
  const invalidate = useInvalidateAnimal(a.id)
  const [type, setType] = useState<EventKind>(kinds[0])
  const [date, setDate] = useState(today)
  const [vaccine, setVaccine] = useState('FMD')
  const [semen, setSemen] = useState('')
  const [positive, setPositive] = useState('true')
  const [condition, setCondition] = useState('')
  const [treatedBy, setTreatedBy] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const m = useMutation({ mutationFn: (body: Record<string, unknown>) => api(`/animals/${a.id}/events`, { body }), onSuccess: invalidate })

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!date || date > today) return setErr(t('Choose a valid date (not in the future).', 'सही तारीख चुनें (आगे की नहीं)।'))
    setErr(null)
    const body: Record<string, unknown> = { type, date }
    if (type === 'vaccination') body.vaccine_code = vaccine
    if (type === 'insemination') Object.assign(body, { method: 'AI', bull_or_semen: semen.trim() || null })
    if (type === 'pregnancy') body.positive = positive === 'true'
    if (type === 'treatment') Object.assign(body, { condition: condition.trim() || null, treated_by: treatedBy.trim() || null })
    m.mutate(body)
  }

  return (
    <Card title={title}>
      <form onSubmit={onSubmit} noValidate className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          {kinds.length > 1 && (
            <Field label={t('Event', 'घटना')} htmlFor={`ev-type-${kinds[0]}`}>
              <Select id={`ev-type-${kinds[0]}`} value={type} onChange={(e) => setType(e.target.value as EventKind)}>
                {kinds.map((k) => (
                  <option key={k} value={k}>
                    {t(...EVENT_LABELS[k])}
                  </option>
                ))}
              </Select>
            </Field>
          )}
          <Field label={t('Date', 'तारीख')} htmlFor={`ev-date-${kinds[0]}`} error={err}>
            <Input id={`ev-date-${kinds[0]}`} type="date" max={today} value={date} onChange={(e) => setDate(e.target.value)} />
          </Field>
          {type === 'vaccination' && (
            <Field label={t('Vaccine', 'टीका')} htmlFor="ev-vax">
              <Select id="ev-vax" value={vaccine} onChange={(e) => setVaccine(e.target.value)}>
                {VACCINE_OPTIONS.map(([c, en, hi]) => (
                  <option key={c} value={c}>
                    {t(en, hi)}
                  </option>
                ))}
              </Select>
            </Field>
          )}
          {type === 'insemination' && (
            <Field label={t('Semen / bull', 'सीमन / सांड')} htmlFor="ev-semen">
              <Input id="ev-semen" value={semen} onChange={(e) => setSemen(e.target.value)} maxLength={80} />
            </Field>
          )}
          {type === 'pregnancy' && (
            <Field label={t('Result', 'नतीजा')} htmlFor="ev-preg">
              <Select id="ev-preg" value={positive} onChange={(e) => setPositive(e.target.value)}>
                <option value="true">{t('Pregnant', 'गाभिन')}</option>
                <option value="false">{t('Not pregnant', 'गाभिन नहीं')}</option>
              </Select>
            </Field>
          )}
          {type === 'treatment' && (
            <>
              <Field label={t('Condition', 'बीमारी')} htmlFor="ev-cond">
                <Input id="ev-cond" value={condition} onChange={(e) => setCondition(e.target.value)} maxLength={120} />
              </Field>
              <Field label={t('Treated by', 'इलाज किसने किया')} htmlFor="ev-by">
                <Input id="ev-by" value={treatedBy} onChange={(e) => setTreatedBy(e.target.value)} maxLength={80} placeholder={t('Dr. …', 'डॉ. …')} />
              </Field>
            </>
          )}
        </div>
        {type === 'treatment' && <p className="text-xs text-ink-2">{t('Saathi does not record medicines or doses — only a note of what the vet treated.', 'साथी दवा/खुराक दर्ज नहीं करता — सिर्फ़ डॉक्टर ने क्या इलाज किया, उसकी याद।')}</p>}
        <FormError error={m.error} />
        <Button type="submit" loading={m.isPending}>
          {t('Save', 'सेव करें')}
        </Button>
        {m.isSuccess && <span className="ml-3 text-xs text-success-text">{t('Saved ✓', 'सेव हो गया ✓')}</span>}
      </form>
    </Card>
  )
}

function DangerZone({ a }: { a: AnimalDetail }) {
  const t = useT()
  const qc = useQueryClient()
  const nav = useNavigate()
  const [status, setStatus] = useState(a.status)
  const patch = useMutation({
    mutationFn: (s: string) => api(`/animals/${a.id}`, { method: 'PATCH', body: { status: s } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['animal', a.id] })
      qc.invalidateQueries({ queryKey: ['animals'] })
    },
  })
  const del = useMutation({
    mutationFn: () => api(`/animals/${a.id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['animals'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      nav('/herd')
    },
  })
  return (
    <Card title={t('Status & records', 'हालत और रिकॉर्ड')}>
      <div className="flex flex-wrap items-end gap-3">
        <Field label={t('Change status', 'हालत बदलें')} htmlFor="status-change">
          <Select id="status-change" value={status} onChange={(e) => setStatus(e.target.value as typeof status)} className="w-48">
            {['milking', 'dry', 'heifer', 'calf', 'sold', 'dead'].map((k) => (
              <option key={k} value={k}>
                {statusLabel(k)}
              </option>
            ))}
          </Select>
        </Field>
        <Button variant="secondary" disabled={status === a.status} loading={patch.isPending} onClick={() => patch.mutate(status)}>
          {t('Update status', 'हालत बदलें')}
        </Button>
        <Button
          variant="ghost"
          className="ml-auto text-critical"
          loading={del.isPending}
          onClick={() => window.confirm(t(`Delete ${a.name} and all of its records? This cannot be undone.`, `${animalName(a)} और उसके सारे रिकॉर्ड मिटाएँ? यह वापस नहीं होगा।`)) && del.mutate()}
        >
          <Trash2 className="size-4" aria-hidden /> {t('Delete animal', 'पशु मिटाएँ')}
        </Button>
      </div>
      <FormError error={patch.error ?? del.error} />
    </Card>
  )
}
