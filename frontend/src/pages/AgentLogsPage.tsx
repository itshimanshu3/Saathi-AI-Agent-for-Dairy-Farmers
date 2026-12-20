import { useQuery } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { ShieldCheck, ShieldAlert } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Badge, Card, EmptyState, ErrorState, PageHeader, Select, Skeleton, Tabs } from '../components/ui'
import { api } from '../lib/api'
import { fmtDateTime, ROUTE_CODES, routeLabel } from '../lib/format'
import { useT } from '../lib/i18n'
import type { AgentRunDetail, AgentRunSummary } from '../lib/types'

export default function AgentLogsPage() {
  const t = useT()
  const [params, setParams] = useSearchParams()
  const selected = params.get('run') ? Number(params.get('run')) : null
  const [route, setRoute] = useState('')
  const [tab, setTab] = useState<'runs' | 'graph'>('runs')
  const runs = useQuery({ queryKey: ['agent-runs', route], queryFn: () => api<AgentRunSummary[]>(`/agent/runs?limit=100${route ? `&route=${route}` : ''}`) })

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('Agent logs', 'एजेंट लॉग')}
        subtitle={t('A trace of every conversation: route, tools, safety checks and latency. For debugging and audit.', 'हर बातचीत का ब्योरा: रास्ता, टूल, सुरक्षा जाँच और समय। जाँच और ऑडिट के लिए।')}
      />
      <Tabs value={tab} onChange={setTab} items={[{ value: 'runs', label: t('Runs', 'रन') }, { value: 'graph', label: t('Agent graph', 'एजेंट ग्राफ़') }]} />
      {tab === 'graph' ? (
        <GraphView />
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-5">
          <Card
            className="lg:col-span-2"
            bodyClassName="p-0"
            title={t('Recent runs', 'हाल के रन')}
            action={
              <Select aria-label={t('Filter by route', 'रास्ते से छाँटें')} value={route} onChange={(e) => setRoute(e.target.value)} className="min-h-8 w-40 text-xs">
                <option value="">{t('All routes', 'सभी रास्ते')}</option>
                {ROUTE_CODES.map((k) => (
                  <option key={k} value={k}>
                    {routeLabel(k)}
                  </option>
                ))}
                <option value="digest">{t('Digest', 'सुबह की खबर')}</option>
              </Select>
            }
          >
            {runs.isLoading ? (
              <Skeleton className="m-4 h-60" />
            ) : runs.isError ? (
              <ErrorState error={runs.error} onRetry={() => runs.refetch()} compact />
            ) : runs.data?.length ? (
              <ul className="max-h-[70vh] divide-y divide-line overflow-y-auto">
                {runs.data.map((r) => (
                  <li key={r.id}>
                    <button
                      onClick={() => setParams({ run: String(r.id) })}
                      className={clsx('w-full px-4 py-2.5 text-left hover:bg-surface-2', selected === r.id && 'bg-accent-soft')}
                      aria-current={selected === r.id}
                    >
                      <div className="flex items-center gap-2 text-xs text-ink-2">
                        <span className="tabular">#{r.id}</span>
                        <span>{fmtDateTime(r.created_at)}</span>
                        <span className="ml-auto tabular">{r.latency_ms ?? '—'} ms</span>
                      </div>
                      <div className="truncate text-sm text-ink">{r.input_text || t('(scheduled)', '(तय समय पर)')}</div>
                      <div className="mt-1 flex flex-wrap gap-1">
                        <Badge>{r.route ? routeLabel(r.route) : '—'}</Badge>
                        {r.intent && <Badge>{r.intent}</Badge>}
                        <Badge tone={r.mode === 'groq' ? 'accent' : 'neutral'}>{r.mode}</Badge>
                        {r.tool_calls > 0 && <Badge>{t(`${r.tool_calls} tools`, `${r.tool_calls} टूल`)}</Badge>}
                        {r.redacted && <Badge tone="serious">{t('redacted', 'हटाया गया')}</Badge>}
                        {r.error && <Badge tone="critical">{t('error', 'गड़बड़')}</Badge>}
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title={t('No runs yet', 'अभी कोई रन नहीं')} hint={t('Write something in chat — every message will show up here.', 'चैट में कुछ लिखिए — हर संदेश यहाँ दिखेगा।')} />
            )}
          </Card>
          <div className="lg:col-span-3">{selected ? <RunDetail id={selected} /> : <Card><EmptyState title={t('Choose a run', 'एक रन चुनें')} hint={t('Select a run to see its steps.', 'उसके कदम देखने के लिए एक रन चुनें।')} /></Card>}</div>
        </div>
      )}
    </div>
  )
}

function RunDetail({ id }: { id: number }) {
  const t = useT()
  const q = useQuery({ queryKey: ['agent-run', id], queryFn: () => api<AgentRunDetail>(`/agent/runs/${id}`) })
  if (q.isLoading) return <Skeleton className="h-80" />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const r = q.data!
  const out = (r.safety as { output?: { redacted?: boolean; drug_or_dose_hits?: string[]; urgency?: string } } | null)?.output
  const inp = (r.safety as { input?: { medicine_request?: boolean; emergency?: boolean; emergency_reasons?: string[] } } | null)?.input
  return (
    <Card title={`Run #${r.id}`} action={<span className="text-xs text-ink-2">{fmtDateTime(r.created_at)} · {r.latency_ms} ms</span>}>
      <div className="space-y-4 text-sm">
        <div>
          <div className="text-xs text-ink-2">{t('Input', 'संदेश')}</div>
          <div className="whitespace-pre-wrap text-ink">{r.input_text || '—'}</div>
        </div>
        <div>
          <div className="text-xs text-ink-2">{t('Reply', 'जवाब')}</div>
          <div className="whitespace-pre-wrap rounded-lg bg-surface-2 p-2 text-ink">{r.output_text}</div>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <Badge>route: {r.route}</Badge>
          <Badge>intent: {r.intent ?? '—'}</Badge>
          <Badge>mode: {r.mode}</Badge>
          <Badge>channel: {r.channel}</Badge>
          <Badge>trigger: {r.trigger}</Badge>
        </div>
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-line p-3 text-xs text-ink">
          {out?.redacted ? <ShieldAlert className="size-4 text-serious" aria-hidden /> : <ShieldCheck className="size-4 text-good" aria-hidden />}
          <span>
            {t('Output guard', 'जवाब की जाँच')}: {out?.redacted ? `${t('redacted', 'हटाया गया')} (${(out.drug_or_dose_hits ?? []).join(', ')})` : t('clean', 'साफ़')}
          </span>
          <span>
            · {t('Medicine request', 'दवा की माँग')}: {inp?.medicine_request ? t('yes (refused)', 'हाँ (मना किया)') : t('no', 'नहीं')}
          </span>
          <span>
            · {t('Emergency check', 'इमरजेंसी जाँच')}: {inp?.emergency ? `${t('yes', 'हाँ')} (${(inp.emergency_reasons ?? []).join(', ')})` : t('no', 'नहीं')}
          </span>
        </div>
        {r.error && <div className="rounded-lg bg-critical-soft p-2 text-xs text-ink">{t('Error', 'गड़बड़')}: {r.error}</div>}
        <div>
          <div className="mb-1 text-xs text-ink-2">
            {t('Steps', 'कदम')} ({r.steps?.length ?? 0})
          </div>
          <ol className="space-y-1.5">
            {(r.steps ?? []).map((s, i) => (
              <li key={i} className="rounded-lg border border-line p-2">
                <div className="text-xs font-medium text-ink">
                  {i + 1}. {String(s.type)}
                  {s.name ? ` · ${String(s.name)}` : ''}
                </div>
                <pre className="mt-1 max-h-48 overflow-auto whitespace-pre-wrap break-words text-[11px] text-ink-2">{JSON.stringify(s, null, 1)}</pre>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </Card>
  )
}

/** Render LangGraph's Mermaid output as a readable node/edge list (no external Mermaid runtime needed). */
function parseMermaid(src: string): { nodes: string[]; edges: { from: string; to: string; label?: string; conditional: boolean }[] } {
  const edges: { from: string; to: string; label?: string; conditional: boolean }[] = []
  const nodes = new Set<string>()
  for (const raw of src.split('\n')) {
    const line = raw.trim().replace(/;$/, '')
    const m = line.match(/^([\w-]+)\s*(-\.->|-->|-\.\s*(.+?)\s*\.->|--\s*(.+?)\s*-->)\s*([\w-]+)/)
    if (m) {
      const label = m[3] ?? m[4]
      edges.push({ from: m[1], to: m[5], label, conditional: m[2].includes('.') })
      nodes.add(m[1])
      nodes.add(m[5])
    }
  }
  return { nodes: [...nodes], edges }
}

function GraphView() {
  const t = useT()
  const q = useQuery({ queryKey: ['agent-graph'], queryFn: () => api<{ turn: string; digest: string }>('/agent/graph'), staleTime: Infinity })
  const [which, setWhich] = useState<'turn' | 'digest'>('turn')
  const parsed = useMemo(() => (q.data ? parseMermaid(q.data[which]) : null), [q.data, which])
  if (q.isLoading) return <Skeleton className="h-64" />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  return (
    <div className="space-y-4">
      <Tabs value={which} onChange={setWhich} items={[{ value: 'turn', label: t('Chat turn graph', 'चैट ग्राफ़') }, { value: 'digest', label: t('Morning digest graph', 'सुबह की खबर का ग्राफ़') }]} />
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card title={t('Edges', 'कड़ियाँ')}>
          <ul className="space-y-1 text-sm">
            {parsed?.edges.map((e, i) => (
              <li key={i} className="flex flex-wrap items-center gap-2">
                <code className="rounded bg-surface-2 px-1.5 text-ink">{e.from}</code>
                <span className="text-ink-2">{e.conditional ? '⇢' : '→'}</span>
                <code className="rounded bg-surface-2 px-1.5 text-ink">{e.to}</code>
                {e.label && <span className="text-xs text-ink-2">({e.label})</span>}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-ink-2">{t('⇢ conditional edge (router decides), → fixed edge.', '⇢ शर्त वाली कड़ी (राउटर तय करता है), → तय कड़ी।')}</p>
        </Card>
        <Card title={t('Mermaid source', 'Mermaid कोड')}>
          <pre className="max-h-96 overflow-auto whitespace-pre text-[11px] text-ink-2">{q.data?.[which]}</pre>
          <p className="mt-2 text-xs text-ink-2">{t('Paste into any Mermaid renderer to draw it.', 'चित्र देखने के लिए इसे किसी Mermaid रेंडरर में चिपकाएँ।')}</p>
        </Card>
      </div>
    </div>
  )
}
