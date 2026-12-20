import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { EarningsChart, ProfitBars } from '../components/charts'
import { Card, EmptyState, ErrorState, PageHeader, Skeleton, StatTile } from '../components/ui'
import { api } from '../lib/api'
import { fmtDate, fmtLitres, fmtNum, fmtRupees } from '../lib/format'
import { useToday } from '../lib/hooks'
import { useT } from '../lib/i18n'
import type { Earnings } from '../lib/types'

type Preset = 'month' | '7' | '30' | '90'
const PRESETS: { value: Preset; label: [string, string] }[] = [
  { value: 'month', label: ['This month', 'इस महीने'] },
  { value: '7', label: ['Last 7 days', 'पिछले 7 दिन'] },
  { value: '30', label: ['Last 30 days', 'पिछले 30 दिन'] },
  { value: '90', label: ['Last 90 days', 'पिछले 90 दिन'] },
]

function rangeFor(p: Preset, today: string): { start: string; end: string } {
  if (p === 'month') return { start: `${today.slice(0, 8)}01`, end: today }
  const d = new Date(`${today}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() - (Number(p) - 1))
  return { start: d.toISOString().slice(0, 10), end: today }
}

export default function EarningsPage() {
  const t = useT()
  const today = useToday()
  const [preset, setPreset] = useState<Preset>('month')
  const { start, end } = useMemo(() => rangeFor(preset, today), [preset, today])
  const q = useQuery({
    queryKey: ['earnings', start, end],
    queryFn: () => api<Earnings>(`/earnings?start=${start}&end=${end}`),
    placeholderData: keepPreviousData,
  })
  const e = q.data
  return (
    <div className="space-y-5">
      <PageHeader title={t('Earnings', 'कमाई')} subtitle={t('Milk income, feed cost and the profit from each animal.', 'दूध की आमदनी, चारे का खर्च और हर पशु का मुनाफ़ा।')} />
      {/* one filter row, above everything it scopes */}
      <div className="flex flex-wrap gap-1" role="group" aria-label={t('Date range', 'समय')}>
        {PRESETS.map((p) => (
          <button
            key={p.value}
            onClick={() => setPreset(p.value)}
            aria-pressed={preset === p.value}
            className={`min-h-9 rounded-full border px-3 text-sm ${preset === p.value ? 'border-accent bg-accent-soft text-ink' : 'border-line text-ink-2 hover:text-ink'}`}
          >
            {preset === p.value && '✓ '}
            {t(...p.label)}
          </button>
        ))}
        <span className="ml-auto self-center text-xs text-ink-2">
          {fmtDate(start, { withYear: true })} – {fmtDate(end, { withYear: true })}
        </span>
      </div>

      {q.isLoading ? (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-24" />
            ))}
          </div>
          <Skeleton className="h-64" />
        </div>
      ) : q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} />
      ) : !e || e.totals.litres === 0 ? (
        <Card>
          <EmptyState title={t('No milk records in this period', 'इस समय में कोई दूध का रिकॉर्ड नहीं')} hint={t('Choose another range or log milk in the chat.', 'दूसरा समय चुनें या चैट में दूध लिखें।')} />
        </Card>
      ) : (
        <div className={q.isFetching ? 'space-y-5 opacity-60 transition-opacity' : 'space-y-5'}>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatTile label={t('Milk', 'दूध')} value={fmtLitres(e.totals.litres)} sub={t(`${e.days} days`, `${e.days} दिन`)} />
            <StatTile
              label={t('Income', 'आमदनी')}
              value={fmtRupees(e.totals.income)}
              sub={e.pricing.mode === 'fat_snf' ? t(`Fat ₹${e.pricing.per_kg_fat}/kg · SNF ₹${e.pricing.per_kg_snf}/kg`, `फ़ैट ₹${e.pricing.per_kg_fat}/किलो · SNF ₹${e.pricing.per_kg_snf}/किलो`) : t(`Flat ₹${e.pricing.flat_per_litre}/L`, `एक रेट ₹${e.pricing.flat_per_litre}/लीटर`)}
            />
            <StatTile label={t('Feed cost', 'चारे का खर्च')} value={fmtRupees(e.totals.feed_cost)} sub={t('Estimated from ration & your feed prices', 'आहार और आपके चारे के दाम से अनुमान')} />
            <StatTile label={t('Profit', 'मुनाफ़ा')} value={fmtRupees(e.totals.profit)} sub={<Link to="/settings" className="underline">{t('Change milk price', 'दूध का रेट बदलें')}</Link>} />
          </div>
          <Card>
            <EarningsChart daily={e.daily} fading={q.isFetching} />
          </Card>
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <Card>
              <ProfitBars rows={e.animals.filter((a) => a.litres > 0 || a.feed_cost > 0).map((a) => ({ name: a.animal_name, profit: a.profit }))} />
            </Card>
            <Card title={t('Per animal', 'हर पशु')} bodyClassName="p-0">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[480px] text-sm">
                  <thead className="bg-surface-2 text-left text-xs text-ink-2">
                    <tr>
                      <th className="px-4 py-2 font-medium">{t('Animal', 'पशु')}</th>
                      <th className="px-4 py-2 text-right font-medium">{t('L/day', 'लीटर/दिन')}</th>
                      <th className="px-4 py-2 text-right font-medium">{t('Fat %', 'फ़ैट %')}</th>
                      <th className="px-4 py-2 text-right font-medium">{t('Income', 'आमदनी')}</th>
                      <th className="px-4 py-2 text-right font-medium">{t('Feed', 'चारा')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {e.animals.map((a) => (
                      <tr key={a.animal_id} className="border-t border-line">
                        <td className="px-4 py-1.5">
                          <Link to={`/herd/${a.animal_id}`} className="text-ink hover:underline">
                            {a.animal_name}
                          </Link>
                        </td>
                        <td className="px-4 py-1.5 text-right text-ink tabular">{fmtNum(a.avg_litres_per_day)}</td>
                        <td className="px-4 py-1.5 text-right text-ink-2 tabular">{fmtNum(a.avg_fat)}</td>
                        <td className="px-4 py-1.5 text-right text-ink tabular">{fmtRupees(a.income)}</td>
                        <td className="px-4 py-1.5 text-right text-ink-2 tabular">{fmtRupees(a.feed_cost)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="border-t border-line px-4 py-2 text-xs text-ink-2">
                {t(
                  "Feed cost is an estimate (least-cost ration for each animal's yield); dry animals and heifers still eat, so they show a cost with no income.",
                  'चारे का खर्च अनुमान है (हर पशु के दूध के हिसाब से सबसे सस्ता आहार); सूखी गाय और बछिया भी खाती हैं, इसलिए उनका खर्च दिखता है पर आमदनी नहीं।',
                )}
              </p>
            </Card>
          </div>
        </div>
      )}
    </div>
  )
}
