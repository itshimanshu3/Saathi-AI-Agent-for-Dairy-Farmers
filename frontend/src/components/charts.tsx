import { clsx } from 'clsx'
import { Table2, LineChart as LineIcon } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, LabelList, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { fmtDate, fmtLitres, fmtNum, fmtRupees } from '../lib/format'
import { currentLang, tr } from '../lib/lang'

/** Charts follow the screen language of the page that renders them. */
const t = (en: string, hi: string) => tr(currentLang(), en, hi)

/* Chart conventions (validated palette, see docs/ARCHITECTURE.md "Charts"):
   2px lines, hairline solid grid, legend for >= 2 series, values in text colours, a table view for every chart
   (the light-mode orange is under 3:1 contrast, so the table is the required relief), crosshair tooltip. */

const AXIS = { stroke: 'var(--axis)', fontSize: 12, tickLine: false, tick: { fill: 'var(--text-2)' } } as const

export interface SeriesDef {
  key: string
  name: string
  color: string
  dashed?: boolean
}

function LegendRow({ series }: { series: SeriesDef[] }) {
  if (series.length < 2) return null
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2" aria-label={t('Legend', 'संकेत')}>
      {series.map((s) => (
        <li key={s.key} className="flex items-center gap-1.5">
          <svg width="16" height="8" aria-hidden>
            <line x1="1" y1="4" x2="15" y2="4" stroke={s.color} strokeWidth="2" strokeLinecap="round" strokeDasharray={s.dashed ? '4 3' : undefined} />
          </svg>
          {s.name}
        </li>
      ))}
    </ul>
  )
}

interface TipPayload {
  dataKey?: string | number
  value?: number | null
  color?: string
}

function ChartTooltip({ active, payload, label, series, format }: {
  active?: boolean
  payload?: TipPayload[]
  label?: string
  series: SeriesDef[]
  format: (v: number) => string
}) {
  if (!active || !payload?.length) return null
  const rows = series
    .map((s) => ({ s, v: payload.find((p) => p.dataKey === s.key)?.value }))
    .filter((r) => r.v != null)
  if (!rows.length) return null
  return (
    <div className="rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-md">
      <div className="mb-1 text-ink-2">{fmtDate(label, { withYear: true })}</div>
      {rows.map(({ s, v }) => (
        <div key={s.key} className="flex items-center gap-2">
          <svg width="12" height="6" aria-hidden>
            <line x1="1" y1="3" x2="11" y2="3" stroke={s.color} strokeWidth="2" strokeLinecap="round" />
          </svg>
          <span className="font-semibold text-ink tabular">{format(v as number)}</span>
          <span className="text-ink-2">{s.name}</span>
        </div>
      ))}
    </div>
  )
}

/** Wrapper: title row, legend, chart/table toggle. The table is always one click away. */
export function ChartFrame({ title, subtitle, series, table, children, fading }: {
  title: ReactNode
  subtitle?: ReactNode
  series: SeriesDef[]
  table: ReactNode
  children: ReactNode
  fading?: boolean
}) {
  const [view, setView] = useState<'chart' | 'table'>('chart')
  return (
    <figure className="space-y-3">
      <figcaption className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="text-sm font-semibold text-ink">{title}</div>
          {subtitle && <div className="text-xs text-ink-2">{subtitle}</div>}
        </div>
        <button
          type="button"
          onClick={() => setView(view === 'chart' ? 'table' : 'chart')}
          className="inline-flex min-h-8 items-center gap-1.5 rounded-md border border-line px-2 text-xs text-ink-2 hover:bg-surface-2 hover:text-ink"
          aria-pressed={view === 'table'}
        >
          {view === 'chart' ? <Table2 className="size-3.5" aria-hidden /> : <LineIcon className="size-3.5" aria-hidden />}
          {view === 'chart' ? t('Table', 'तालिका') : t('Chart', 'चार्ट')}
        </button>
      </figcaption>
      {view === 'chart' ? (
        <div className={clsx('transition-opacity', fading && 'opacity-50')}>
          <LegendRow series={series} />
          {children}
        </div>
      ) : (
        <div className="max-h-80 overflow-auto rounded-lg border border-line">{table}</div>
      )}
    </figure>
  )
}

export function DataTable({ columns, rows }: { columns: { key: string; label: string; align?: 'right' }[]; rows: Record<string, ReactNode>[] }) {
  return (
    <table className="w-full text-sm">
      <thead className="sticky top-0 bg-surface-2 text-left text-xs text-ink-2">
        <tr>
          {columns.map((c) => (
            <th key={c.key} scope="col" className={clsx('px-3 py-2 font-medium', c.align === 'right' && 'text-right')}>
              {c.label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} className="border-t border-line">
            {columns.map((c) => (
              <td key={c.key} className={clsx('px-3 py-1.5 text-ink', c.align === 'right' && 'text-right tabular')}>
                {r[c.key]}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

const tickDate = (v: string) => fmtDate(v)

/* ---------------------------------------------------------------- milk: actual + forecast */
export function MilkChart({ series, forecast, baseline, fading }: {
  series: { date: string; total: number }[]
  forecast: { date: string; litres: number }[]
  baseline?: number | null
  fading?: boolean
}) {
  const defs: SeriesDef[] = [
    { key: 'actual', name: t('Recorded (litres/day)', 'दर्ज (लीटर/दिन)'), color: 'var(--series-1)' },
    { key: 'forecast', name: t('Expected (lactation curve)', 'अनुमान (ब्यांत वक्र)'), color: 'var(--series-2)', dashed: true },
  ]
  const byDate = new Map<string, { date: string; actual?: number; forecast?: number }>()
  for (const s of series) byDate.set(s.date, { date: s.date, actual: s.total })
  for (const f of forecast) byDate.set(f.date, { ...(byDate.get(f.date) ?? { date: f.date }), forecast: f.litres })
  const data = [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date))
  const last = series.at(-1)
  return (
    <ChartFrame
      title={t('Daily milk', 'रोज़ का दूध')}
      subtitle={baseline ? `${t('Baseline (last 14 days median)', 'सामान्य (पिछले 14 दिन का मध्य)')}: ${fmtLitres(baseline)}` : undefined}
      series={defs}
      fading={fading}
      table={
        <DataTable
          columns={[{ key: 'date', label: t('Date', 'तारीख') }, { key: 'actual', label: t('Recorded', 'दर्ज'), align: 'right' }, { key: 'forecast', label: t('Expected', 'अनुमान'), align: 'right' }]}
          rows={[...data].reverse().map((d) => ({ date: fmtDate(d.date, { withYear: true }), actual: fmtLitres(d.actual), forecast: fmtLitres(d.forecast) }))}
        />
      }
    >
      <div className="h-64 w-full" data-testid="milk-chart">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 12, right: 48, bottom: 4, left: -12 }}>
            <CartesianGrid vertical={false} stroke="var(--grid)" />
            <XAxis dataKey="date" tickFormatter={tickDate} minTickGap={28} {...AXIS} />
            <YAxis width={44} allowDecimals={false} {...AXIS} />
            {baseline ? <ReferenceLine y={baseline} stroke="var(--axis)" strokeWidth={1} /> : null}
            <Tooltip
              cursor={{ stroke: 'var(--axis)', strokeWidth: 1 }}
              content={<ChartTooltip series={defs} format={(v) => fmtLitres(v)} />}
            />
            <Line type="monotone" dataKey="actual" stroke="var(--series-1)" strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface)' }} isAnimationActive={false} connectNulls={false}>
              {last && (
                <LabelList
                  dataKey="actual"
                  content={({ x, y, index, value }) =>
                    index === data.findIndex((d) => d.date === last.date) ? (
                      <text x={Number(x) + 6} y={Number(y)} dy={4} fontSize={12} fill="var(--text)" fontWeight={600}>
                        {fmtNum(Number(value))}
                      </text>
                    ) : null
                  }
                />
              )}
            </Line>
            <Line type="monotone" dataKey="forecast" stroke="var(--series-2)" strokeWidth={2} strokeDasharray="5 4" dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface)' }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </ChartFrame>
  )
}

/* ---------------------------------------------------------------- herd trend: one series, area wash */
export function TrendChart({ data, title, subtitle }: { data: { date: string; litres: number }[]; title: string; subtitle?: string }) {
  const defs: SeriesDef[] = [{ key: 'litres', name: t('Herd total', 'सभी पशु कुल'), color: 'var(--series-1)' }]
  const last = data.at(-1)
  return (
    <ChartFrame
      title={title}
      subtitle={subtitle}
      series={defs}
      table={
        <DataTable
          columns={[{ key: 'date', label: t('Date', 'तारीख') }, { key: 'litres', label: t('Litres', 'लीटर'), align: 'right' }]}
          rows={[...data].reverse().map((d) => ({ date: fmtDate(d.date, { withYear: true }), litres: fmtLitres(d.litres) }))}
        />
      }
    >
      <div className="h-52 w-full" data-testid="trend-chart">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ top: 12, right: 44, bottom: 4, left: -12 }}>
            <CartesianGrid vertical={false} stroke="var(--grid)" />
            <XAxis dataKey="date" tickFormatter={tickDate} minTickGap={32} {...AXIS} />
            <YAxis width={44} allowDecimals={false} domain={[0, 'auto']} {...AXIS} />
            <Tooltip cursor={{ stroke: 'var(--axis)', strokeWidth: 1 }} content={<ChartTooltip series={defs} format={(v) => fmtLitres(v)} />} />
            <Area type="monotone" dataKey="litres" stroke="var(--series-1)" strokeWidth={2} fill="var(--series-1)" fillOpacity={0.1} isAnimationActive={false} activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface)' }}>
              <LabelList
                dataKey="litres"
                content={({ x, y, index, value }) =>
                  last && index === data.length - 1 ? (
                    <text x={Number(x) + 6} y={Number(y)} dy={4} fontSize={12} fill="var(--text)" fontWeight={600}>
                      {fmtNum(Number(value))}
                    </text>
                  ) : null
                }
              />
            </Area>
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </ChartFrame>
  )
}

/* ---------------------------------------------------------------- earnings: income vs feed cost (same unit, one axis) */
export function EarningsChart({ daily, fading }: { daily: { date: string; income: number; feed_cost: number }[]; fading?: boolean }) {
  const defs: SeriesDef[] = [
    { key: 'income', name: t('Milk income', 'दूध की आमदनी'), color: 'var(--series-1)' },
    { key: 'feed_cost', name: t('Feed cost (estimated)', 'चारे का खर्च (अनुमान)'), color: 'var(--series-2)' },
  ]
  return (
    <ChartFrame
      title={t('Income vs feed cost per day', 'रोज़ की आमदनी और चारे का खर्च')}
      series={defs}
      fading={fading}
      table={
        <DataTable
          columns={[{ key: 'date', label: t('Date', 'तारीख') }, { key: 'income', label: t('Income', 'आमदनी'), align: 'right' }, { key: 'feed', label: t('Feed cost', 'चारा खर्च'), align: 'right' }, { key: 'net', label: t('Net', 'बचत'), align: 'right' }]}
          rows={[...daily].reverse().map((d) => ({ date: fmtDate(d.date, { withYear: true }), income: fmtRupees(d.income), feed: fmtRupees(d.feed_cost), net: fmtRupees(d.income - d.feed_cost) }))}
        />
      }
    >
      <div className="h-60 w-full" data-testid="earnings-chart">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={daily} margin={{ top: 12, right: 16, bottom: 4, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--grid)" />
            <XAxis dataKey="date" tickFormatter={tickDate} minTickGap={28} {...AXIS} />
            <YAxis width={56} tickFormatter={(v: number) => (v >= 1000 ? `₹${(v / 1000).toFixed(1)}K` : `₹${v}`)} {...AXIS} />
            <Tooltip cursor={{ stroke: 'var(--axis)', strokeWidth: 1 }} content={<ChartTooltip series={defs} format={(v) => fmtRupees(v)} />} />
            <Line type="monotone" dataKey="income" stroke="var(--series-1)" strokeWidth={2} dot={false} isAnimationActive={false} activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface)' }} />
            <Line type="monotone" dataKey="feed_cost" stroke="var(--series-2)" strokeWidth={2} dot={false} isAnimationActive={false} activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface)' }} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </ChartFrame>
  )
}

/* ---------------------------------------------------------------- profit per animal: polarity (blue +, red -) */
export function ProfitBars({ rows }: { rows: { name: string; profit: number }[] }) {
  const data = [...rows].sort((a, b) => b.profit - a.profit)
  const height = Math.max(120, data.length * 34 + 24)
  return (
    <ChartFrame
      title={t('Profit per animal (income − estimated feed cost)', 'हर पशु का मुनाफ़ा (आमदनी − अनुमानित चारा खर्च)')}
      subtitle={t('Blue: profit · Red: loss', 'नीला: मुनाफ़ा · लाल: घाटा')}
      series={[]}
      table={
        <DataTable columns={[{ key: 'name', label: t('Animal', 'पशु') }, { key: 'profit', label: t('Profit', 'मुनाफ़ा'), align: 'right' }]} rows={data.map((d) => ({ name: d.name, profit: fmtRupees(d.profit) }))} />
      }
    >
      <div style={{ height }} className="w-full" data-testid="profit-bars">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 4, right: 64, bottom: 4, left: 8 }} barCategoryGap={8}>
            <CartesianGrid horizontal={false} stroke="var(--grid)" />
            <XAxis type="number" tickFormatter={(v: number) => (Math.abs(v) >= 1000 ? `₹${(v / 1000).toFixed(0)}K` : `₹${v}`)} {...AXIS} />
            <YAxis type="category" dataKey="name" width={76} {...AXIS} />
            <ReferenceLine x={0} stroke="var(--axis)" />
            <Tooltip cursor={{ fill: 'var(--surface-2)' }} content={<ProfitTip />} />
            <Bar dataKey="profit" maxBarSize={20} radius={[0, 4, 4, 0]} isAnimationActive={false}>
              {data.map((d) => (
                <Cell key={d.name} fill={d.profit >= 0 ? 'var(--series-1)' : 'var(--series-neg)'} />
              ))}
              <LabelList dataKey="profit" position="right" formatter={(v: unknown) => fmtRupees(Number(v))} style={{ fill: 'var(--text)', fontSize: 12 }} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartFrame>
  )
}

function ProfitTip({ active, payload }: { active?: boolean; payload?: { payload: { name: string; profit: number } }[] }) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <div className="rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-md">
      <span className="font-semibold text-ink tabular">{fmtRupees(p.profit)}</span> <span className="text-ink-2">{p.name}</span>
    </div>
  )
}
