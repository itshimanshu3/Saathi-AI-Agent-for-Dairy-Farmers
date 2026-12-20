import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CalendarClock, Check, CloudSun, Droplets, IndianRupee, MessageCircle, Thermometer, TrendingDown } from 'lucide-react'
import { Link } from 'react-router-dom'
import { TrendChart } from '../components/charts'
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, Skeleton, StatTile, StatusDot, UrgencyBadge } from '../components/ui'
import { api } from '../lib/api'
import { fmtDate, fmtLitres, fmtPct, fmtRupees, relativeDay, symptomLabel } from '../lib/format'
import { useDashboard } from '../lib/hooks'
import { useT } from '../lib/i18n'
import type { Dashboard, WeatherDay } from '../lib/types'

const HEAT_ADVICE: Record<string, [string, string]> = {
  shade: ['Keep the animals in shade', 'पशुओं को छाँव में रखें'],
  water: ['Cool water 3–4 times a day', 'दिन में 3–4 बार ठंडा पानी'],
  bath: ['Bathe them / sprinkle water at midday', 'दोपहर में नहलाएँ / पानी छिड़कें'],
  feed_timing: ['Feed in the cool morning and evening', 'चारा सुबह-शाम ठंडे समय दें'],
}

const STRESS_WORD: Record<string, [string, string]> = {
  none: ['OK', 'ठीक'],
  mild: ['mild', 'हल्का'],
  moderate: ['moderate', 'मध्यम'],
  severe: ['severe', 'गंभीर'],
}

const STRESS_TONE = { none: 'good', mild: 'warning', moderate: 'serious', severe: 'critical' } as const

export default function DashboardPage() {
  const t = useT()
  const q = useDashboard()
  if (q.isLoading) return <DashboardSkeleton />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d = q.data as Dashboard
  return (
    <div className="space-y-5">
      <PageHeader
        title={t(`Hello, ${d.farmer.name.split(' ')[0]}`, `नमस्ते, ${d.farmer.name.split(' ')[0]} जी`)}
        subtitle={`${fmtDate(d.today, { withYear: true })} · ${[d.farmer.village, d.farmer.district].filter(Boolean).join(', ')}`}
        actions={
          <Link to="/chat">
            <Button>
              <MessageCircle className="size-4" aria-hidden /> {t('Talk to Saathi', 'साथी से बात करें')}
            </Button>
          </Link>
        }
      />

      {d.pending_conversation && (
        <Link to="/chat" className="block rounded-xl border border-line bg-accent-soft px-4 py-3 text-sm text-ink">
          {d.pending_conversation === 'confirm'
            ? t('Saathi is waiting for your answer (save confirmation). Open chat →', 'साथी आपके जवाब का इंतज़ार कर रहा है (सेव की पुष्टि)। चैट खोलें →')
            : t('Saathi is waiting for your answer (health questions). Open chat →', 'साथी आपके जवाब का इंतज़ार कर रहा है (सेहत के सवाल)। चैट खोलें →')}
        </Link>
      )}

      <Attention d={d} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label={t("Yesterday's milk", 'कल का दूध')} value={fmtLitres(d.milk.yesterday_litres)} icon={<Droplets className="size-4" aria-hidden />} sub={t(`${d.herd.by_status.milking ?? 0} milking animals`, `${d.herd.by_status.milking ?? 0} पशु दूध दे रहे`)} />
        <StatTile label={t("Yesterday's income", 'कल की कमाई')} value={fmtRupees(d.milk.yesterday_income)} icon={<IndianRupee className="size-4" aria-hidden />} sub={t('Estimated from fat/SNF pricing', 'फ़ैट/SNF के रेट से अनुमान')} />
        <StatTile label={t('This month', 'इस महीने')} value={fmtRupees(d.milk.month_income)} sub={t(`${fmtLitres(d.milk.month_litres)} so far`, `अब तक ${fmtLitres(d.milk.month_litres)}`)} />
        <StatTile label={t("This month's profit", 'महीने का मुनाफ़ा')} value={fmtRupees(d.milk.month_profit)} sub={<Link to="/earnings" className="underline">{t('after estimated feed cost', 'अनुमानित चारा खर्च के बाद')}</Link>} />
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          {d.milk.trend.length ? (
            <TrendChart data={d.milk.trend} title={t('Herd milk, last 30 days', 'सभी पशुओं का दूध, पिछले 30 दिन')} subtitle={t('Litres per day, all animals', 'रोज़ के लीटर, सभी पशु')} />
          ) : (
            <EmptyState title={t('No milk records yet', 'अभी तक दूध का रिकॉर्ड नहीं')} hint={t("Write in chat: 'Gauri gave 6 litres this morning'", "चैट में लिखें: 'गौरी ने आज सुबह 6 लीटर दिया'")} />
          )}
        </Card>
        <WeatherCard d={d} />
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <RemindersCard d={d} />
        <Card title={t('Open health cases', 'खुले बीमारी के केस')} action={<Link to="/herd" className="text-xs text-ink-2 underline">{t('Herd', 'पशु')}</Link>}>
          {d.open_cases.length ? (
            <ul className="divide-y divide-line">
              {d.open_cases.map((c) => (
                <li key={c.id} className="flex flex-wrap items-center gap-2 py-2.5">
                  {c.animal_id ? (
                    <Link to={`/herd/${c.animal_id}`} className="font-medium text-ink underline-offset-2 hover:underline">
                      {c.animal_name}
                    </Link>
                  ) : (
                    <span className="font-medium text-ink">{t('Herd', 'पशु')}</span>
                  )}
                  <UrgencyBadge level={c.urgency} />
                  <span className="w-full text-sm text-ink-2">{c.symptoms.map((s) => symptomLabel(s)).join(', ')}</span>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title={t('No open health cases', 'कोई खुला केस नहीं')} hint={t('If an animal is unwell, tell Saathi in chat.', 'किसी पशु को तकलीफ़ हो तो चैट में बताएँ।')} />
          )}
        </Card>
      </div>
    </div>
  )
}

function Attention({ d }: { d: Dashboard }) {
  const t = useT()
  const items: { key: string; tone: 'critical' | 'serious' | 'warning'; text: React.ReactNode }[] = []
  for (const y of d.yield_drops) {
    items.push({
      key: `drop-${y.animal_id}`,
      tone: (y.drop_pct ?? 0) >= 0.3 ? 'critical' : 'serious',
      text: (
        <>
          <Link to={`/herd/${y.animal_id}`} className="font-medium underline-offset-2 hover:underline">
            {y.animal_name}
          </Link>
          {t(
            `'s milk is ${fmtPct(y.drop_pct)} lower (${fmtLitres(y.recent)} vs usual ${fmtLitres(y.baseline)}) for ${y.days_low} days. Check feed, fever and udder.`,
            ` का दूध ${fmtPct(y.drop_pct)} कम (${fmtLitres(y.recent)}, आम तौर पर ${fmtLitres(y.baseline)}), ${y.days_low} दिन से। चारा, बुखार, थन जाँचें।`,
          )}
        </>
      ),
    })
  }
  if (d.weather.heat_stress.alert && d.weather.heat_stress.worst_day) {
    items.push({ key: 'heat', tone: 'serious', text: t(`Heat stress (THI ${d.weather.heat_stress.worst_day.thi}) on ${fmtDate(d.weather.heat_stress.worst_day.date)}. Arrange shade and water.`, `गर्मी का तनाव (THI ${d.weather.heat_stress.worst_day.thi}) ${fmtDate(d.weather.heat_stress.worst_day.date)} को। छाँव और पानी का इंतज़ाम करें।`) })
  }
  for (const a of d.alerts.slice(0, 3)) {
    items.push({ key: `alert-${a.id}`, tone: a.severity === 'high' ? 'critical' : 'warning', text: a.message })
  }
  if (!items.length) return null
  return (
    <Card title={<span className="flex items-center gap-2"><TrendingDown className="size-4" aria-hidden /> {t('Needs attention', 'ध्यान दें')}</span>}>
      <ul className="space-y-2">
        {items.map((i) => (
          <li key={i.key} className="flex items-start gap-2 text-sm text-ink">
            <span className="mt-0.5">
              <StatusDot tone={i.tone} />
            </span>
            <span>{i.text}</span>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function WeatherCard({ d }: { d: Dashboard }) {
  const t = useT()
  const w = d.weather
  return (
    <Card
      title={<span className="flex items-center gap-2"><CloudSun className="size-4" aria-hidden /> {t('Weather · heat stress', 'मौसम · गर्मी का तनाव')}</span>}
      action={w.is_mock ? <Badge tone="neutral">{t('demo data', 'डेमो डेटा')}</Badge> : <Badge tone="neutral">{w.provider}</Badge>}
    >
      {w.days.length ? (
        <ul className="space-y-2">
          {w.days.map((day: WeatherDay) => (
            <li key={day.date} className="flex items-center justify-between gap-2 text-sm">
              <span className="w-20 text-ink-2">{relativeDay(day.date, d.today)}</span>
              <span className="flex items-center gap-1 whitespace-nowrap text-ink tabular">
                <Thermometer className="size-3.5 text-ink-2" aria-hidden />
                {Math.round(day.temp_max_c)}° / {Math.round(day.temp_min_c)}°
              </span>
              <span className="whitespace-nowrap text-xs text-ink-2 tabular">THI {day.thi}</span>
              <Badge tone={STRESS_TONE[day.stress] ?? 'neutral'}>
                <StatusDot tone={STRESS_TONE[day.stress] ?? 'good'} />
                {STRESS_WORD[day.stress] ? t(...STRESS_WORD[day.stress]) : day.stress}
              </Badge>
            </li>
          ))}
        </ul>
      ) : (
        <EmptyState title={t('No weather data', 'मौसम का डेटा नहीं मिला')} />
      )}
      {w.heat_stress.advice_keys.length > 0 && (
        <ul className="mt-3 list-disc space-y-1 border-t border-line pl-5 pt-3 text-xs text-ink-2">
          {w.heat_stress.advice_keys.map((k) => (
            <li key={k}>{HEAT_ADVICE[k] ? t(...HEAT_ADVICE[k]) : k}</li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function RemindersCard({ d }: { d: Dashboard }) {
  const t = useT()
  const qc = useQueryClient()
  const done = useMutation({
    mutationFn: (id: number) => api(`/reminders/${id}/done`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['reminders'] })
    },
  })
  const due = d.reminders.slice(0, 6)
  return (
    <Card title={<span className="flex items-center gap-2"><CalendarClock className="size-4" aria-hidden /> {t('Due soon', 'आज के काम')}</span>} action={<Link to="/reminders" className="text-xs text-ink-2 underline">{t('All', 'सभी')}</Link>}>
      {due.length ? (
        <ul className="divide-y divide-line">
          {due.map((r) => {
            const overdue = r.due_date < d.today
            return (
              <li key={r.id} className="flex items-center gap-3 py-2.5">
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium text-ink">{r.title}</div>
                  <div className="flex items-center gap-1.5 text-xs text-ink-2">
                    {overdue && <StatusDot tone="critical" />}
                    {overdue ? t('Overdue · ', 'बाकी · ') : ''}
                    {relativeDay(r.due_date, d.today)}
                  </div>
                </div>
                <Button variant="secondary" className="min-h-8 px-2.5 text-xs" onClick={() => done.mutate(r.id)} loading={done.isPending && done.variables === r.id} aria-label={t(`Mark done: ${r.title}`, `हो गया: ${r.title}`)}>
                  <Check className="size-3.5" aria-hidden /> {t('Done', 'हो गया')}
                </Button>
              </li>
            )
          })}
        </ul>
      ) : (
        <EmptyState title={t('All done', 'सब काम हो गए')} hint={t('No reminders due.', 'कोई काम बाकी नहीं।')} />
      )}
      {done.isError && <p className="mt-2 text-xs text-critical">{(done.error as Error).message}</p>}
    </Card>
  )
}

function DashboardSkeleton() {
  const t = useT()
  return (
    <div className="space-y-5" aria-busy="true" aria-label={t('Loading dashboard', 'होम लोड हो रहा है')}>
      <Skeleton className="h-8 w-60" />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-24" />
        ))}
      </div>
      <Skeleton className="h-64" />
    </div>
  )
}
