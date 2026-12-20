import { useQuery } from '@tanstack/react-query'
import { CalendarHeart, Info, Syringe } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Card, EmptyState, ErrorState, PageHeader, Skeleton, StatusDot, Tabs } from '../components/ui'
import { api } from '../lib/api'
import { breedingLabel, breedingNote, fmtDate, localName, relativeDay, vaccineStatusLabel } from '../lib/format'
import { useToday } from '../lib/hooks'
import { useT } from '../lib/i18n'
import type { BreedingStatus, VaccineDue } from '../lib/types'

interface VaccinePlanner {
  schedule: { state: string; status: string; status_hi?: string; sources: string[]; items: { code: string; name_en: string; name_hi: string; note: string; note_hi?: string }[] }
  items: VaccineDue[]
}

interface BreedingPlanner {
  calendar: { animal_id: number; animal_name: string; kind: string; date: string; state: string }[]
  animals: BreedingStatus[]
  constants: { heat_cycle_days: number; gestation_days: Record<string, number>; pregnancy_check_after_ai_days: number; dry_off_before_calving_days: number; ai_rule: string }
}

const EVENT_KIND: Record<string, [string, string]> = {
  heat: ['Expected heat', 'संभावित गर्मी'],
  pregnancy_check: ['Pregnancy check', 'गाभिन जाँच'],
  dry_off: ['Dry-off', 'दूध सुखाना'],
  calving: ['Expected calving', 'संभावित ब्याना'],
}

const VAX_ORDER: Record<string, number> = { overdue: 0, due_soon: 1, upcoming: 2, done: 3, not_applicable: 4 }

export default function PlannerPage() {
  const t = useT()
  const [tab, setTab] = useState<'vaccines' | 'breeding'>('vaccines')
  return (
    <div className="space-y-5">
      <PageHeader title={t('Vaccine & breeding planner', 'टीका और गर्भ योजना')} subtitle={t('Vaccines and breeding at a glance — with automatic reminders.', 'टीकों और गर्भ का हिसाब — अपने-आप याद-दिहानी के साथ।')} />
      <Tabs
        value={tab}
        onChange={setTab}
        items={[
          { value: 'vaccines', label: <span className="flex items-center gap-1.5"><Syringe className="size-4" aria-hidden /> {t('Vaccines', 'टीके')}</span> },
          { value: 'breeding', label: <span className="flex items-center gap-1.5"><CalendarHeart className="size-4" aria-hidden /> {t('Breeding', 'गर्भ')}</span> },
        ]}
      />
      {tab === 'vaccines' ? <Vaccines /> : <Breeding />}
    </div>
  )
}

function Vaccines() {
  const t = useT()
  const today = useToday()
  const q = useQuery({ queryKey: ['planner', 'vaccines'], queryFn: () => api<VaccinePlanner>('/planner/vaccines') })
  const [show, setShow] = useState<'due' | 'all'>('due')
  const rows = useMemo(
    () =>
      (q.data?.items ?? [])
        .filter((v) => (show === 'due' ? v.status === 'overdue' || v.status === 'due_soon' : v.status !== 'not_applicable'))
        .sort((a, b) => VAX_ORDER[a.status] - VAX_ORDER[b.status] || (a.due_date ?? '').localeCompare(b.due_date ?? '')),
    [q.data, show],
  )
  if (q.isLoading) return <Skeleton className="h-64" />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const s = q.data!.schedule
  return (
    <div className="space-y-4">
      <div className="flex items-start gap-2 rounded-xl border border-line bg-warning-soft px-4 py-3 text-xs text-ink">
        <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
        <span>
          <strong>{t(s.status, s.status_hi ?? s.status)}</strong>{' '}
          {t('Confirm the campaign dates with your block veterinary hospital.', 'अपने ब्लॉक के पशु चिकित्सालय से अभियान की तारीख पक्की करें।')} {t('Sources', 'स्रोत')}: {s.sources.join('; ')}
        </span>
      </div>
      <Tabs value={show} onChange={setShow} items={[{ value: 'due', label: t('Overdue & due soon', 'बाकी और जल्द') }, { value: 'all', label: t('All animals', 'सभी पशु') }]} />
      <Card bodyClassName="p-0">
        {rows.length ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-sm">
              <thead className="bg-surface-2 text-left text-xs text-ink-2">
                <tr>
                  <th className="px-4 py-2 font-medium">{t('Animal', 'पशु')}</th>
                  <th className="px-4 py-2 font-medium">{t('Vaccine', 'टीका')}</th>
                  <th className="px-4 py-2 font-medium">{t('Due', 'तारीख')}</th>
                  <th className="px-4 py-2 font-medium">{t('Last given', 'पिछली बार')}</th>
                  <th className="px-4 py-2 font-medium">{t('Status', 'हालत')}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((v) => (
                  <tr key={`${v.animal_id}-${v.code}`} className="border-t border-line">
                    <td className="px-4 py-2">
                      <Link to={`/herd/${v.animal_id}`} className="font-medium text-ink hover:underline">
                        {v.animal_name}
                      </Link>
                    </td>
                    <td className="px-4 py-2 text-ink">{localName(v)}</td>
                    <td className="px-4 py-2 text-ink">
                      {fmtDate(v.due_date, { withYear: true })}
                      <div className="text-xs text-ink-2">{v.due_date ? relativeDay(v.due_date, today) : ''}</div>
                    </td>
                    <td className="px-4 py-2 text-ink-2">{fmtDate(v.last_given, { withYear: true })}</td>
                    <td className="px-4 py-2">
                      <Badge tone={v.status === 'overdue' ? 'critical' : v.status === 'due_soon' ? 'warning' : v.status === 'done' ? 'good' : 'neutral'}>
                        {v.status === 'overdue' && <StatusDot tone="critical" />}
                        {vaccineStatusLabel(v.status)}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title={t('No vaccines due', 'कोई टीका बाकी नहीं')} hint={t('Nothing overdue or due in the next 14 days.', 'अगले 14 दिन में कुछ बाकी या ज़रूरी नहीं।')} />
        )}
      </Card>
    </div>
  )
}

function Breeding() {
  const t = useT()
  const today = useToday()
  const q = useQuery({ queryKey: ['planner', 'breeding'], queryFn: () => api<BreedingPlanner>('/planner/breeding') })
  if (q.isLoading) return <Skeleton className="h-64" />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d = q.data!
  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-5">
      <Card title={t('Upcoming breeding events', 'आने वाली गर्भ की घटनाएँ')} className="lg:col-span-2" bodyClassName="p-0">
        {d.calendar.length ? (
          <ul className="divide-y divide-line">
            {d.calendar.map((e, i) => (
              <li key={i} className="flex items-center gap-3 px-4 py-2.5">
                <div className="w-16 shrink-0 text-center">
                  <div className="text-sm font-semibold text-ink">{fmtDate(e.date)}</div>
                  <div className="text-[11px] text-ink-2">{relativeDay(e.date, today)}</div>
                </div>
                <div className="min-w-0 flex-1">
                  <Link to={`/herd/${e.animal_id}`} className="text-sm font-medium text-ink hover:underline">
                    {e.animal_name}
                  </Link>
                  <div className="text-xs text-ink-2">{EVENT_KIND[e.kind] ? t(...EVENT_KIND[e.kind]) : e.kind}</div>
                </div>
                {e.date < today && <Badge tone="critical">{t('overdue', 'बाकी')}</Badge>}
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title={t('No upcoming breeding events', 'आगे कोई गर्भ की घटना नहीं')} />
        )}
      </Card>
      <Card title={t('Herd breeding status', 'सभी पशुओं की गर्भ स्थिति')} className="lg:col-span-3" bodyClassName="p-0">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-sm">
            <thead className="bg-surface-2 text-left text-xs text-ink-2">
              <tr>
                <th className="px-4 py-2 font-medium">{t('Animal', 'पशु')}</th>
                <th className="px-4 py-2 font-medium">{t('State', 'स्थिति')}</th>
                <th className="px-4 py-2 font-medium">{t('Next heat', 'अगली गर्मी')}</th>
                <th className="px-4 py-2 font-medium">{t('Calving', 'ब्याना')}</th>
              </tr>
            </thead>
            <tbody>
              {d.animals.map((b) => (
                <tr key={b.animal_id} className="border-t border-line align-top">
                  <td className="px-4 py-2">
                    <Link to={`/herd/${b.animal_id}`} className="font-medium text-ink hover:underline">
                      {b.animal_name}
                    </Link>
                    {b.notes.map((n) => (
                      <div key={n} className="text-[11px] text-ink-2">
                        {breedingNote(n)}
                      </div>
                    ))}
                  </td>
                  <td className="px-4 py-2 text-ink">
                    {breedingLabel(b.state)}
                    {b.repeat_breeder && (
                      <div className="mt-1">
                        <Badge tone="serious">{t('repeat breeder', 'बार-बार AI')}</Badge>
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-2 text-ink">{fmtDate(b.next_heat_date)}</td>
                  <td className="px-4 py-2 text-ink">{fmtDate(b.expected_calving_date, { withYear: true })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="border-t border-line px-4 py-3 text-xs text-ink-2">
          {t(
            `Heat cycle ${d.constants.heat_cycle_days} days · gestation cow ${d.constants.gestation_days.cow} / buffalo ${d.constants.gestation_days.buffalo} days · pregnancy check ${d.constants.pregnancy_check_after_ai_days} days after AI · dry-off ${d.constants.dry_off_before_calving_days} days before calving. Heat seen in the morning → AI the same evening; seen in the evening → AI next morning.`,
            `गर्मी का चक्र ${d.constants.heat_cycle_days} दिन · गर्भ काल गाय ${d.constants.gestation_days.cow} / भैंस ${d.constants.gestation_days.buffalo} दिन · AI के ${d.constants.pregnancy_check_after_ai_days} दिन बाद गाभिन जाँच · ब्याने से ${d.constants.dry_off_before_calving_days} दिन पहले दूध सुखाएँ। सुबह गर्मी दिखे → उसी शाम AI; शाम को दिखे → अगली सुबह AI।`,
          )}
        </p>
      </Card>
    </div>
  )
}
