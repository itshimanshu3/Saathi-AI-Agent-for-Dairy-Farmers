import { useQuery } from '@tanstack/react-query'
import { BookOpen, Search } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Badge, Button, Card, EmptyState, ErrorState, Input, PageHeader, Select, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { useLang, useT } from '../lib/i18n'
import type { KnowledgeDoc, KnowledgeHit } from '../lib/types'

const EXAMPLES = {
  en: ['mastitis', 'lumpy skin disease', 'HS vaccine', 'bloat', 'livestock insurance', '1962 ambulance', 'heat stress care'],
  hi: ['थनैला', 'लम्पी', 'गलघोटू टीका', 'अफारा', 'पशु बीमा', '1962 एम्बुलेंस', 'गर्मी में देखभाल'],
}

const CATEGORY: Record<string, [string, string]> = { vet: ['Vet guidance', 'पशु चिकित्सा'], schemes: ['Schemes', 'योजनाएँ'] }

/** Each knowledge file has English sections plus "Hindi summary" / "Hindi first steps"; show the reader's language. */
const isHindiSection = (section: string) => section.toLowerCase().startsWith('hindi')

export default function KnowledgePage() {
  const t = useT()
  const lang = useLang()
  const [params, setParams] = useSearchParams()
  const query = params.get('q') ?? ''
  const category = params.get('category') ?? ''
  const [draft, setDraft] = useState(query)
  const docs = useQuery({ queryKey: ['knowledge-docs'], queryFn: () => api<{ documents: KnowledgeDoc[]; index: Record<string, unknown> }>('/knowledge/docs'), staleTime: 300_000 })
  const search = useQuery({
    queryKey: ['knowledge', query, category],
    queryFn: () => api<{ query: string; results: KnowledgeHit[] }>(`/knowledge/search?q=${encodeURIComponent(query)}&k=6${category ? `&category=${category}` : ''}`),
    enabled: query.trim().length >= 2,
  })

  function go(q: string, c = category) {
    const next: Record<string, string> = {}
    if (q.trim()) next.q = q.trim().slice(0, 200)
    if (c) next.category = c
    setParams(next)
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('Knowledge', 'जानकारी')}
        subtitle={t('Search vet guidance and government schemes — the same documents Saathi uses for its answers (RAG).', 'पशु चिकित्सा सलाह और सरकारी योजनाओं में खोजें — वही दस्तावेज़ जिनसे साथी जवाब देता है (RAG)।')}
      />
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(e: FormEvent) => {
          e.preventDefault()
          go(draft)
        }}
      >
        <div className="relative min-w-0 flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-2" aria-hidden />
          <Input aria-label={t('Search knowledge', 'जानकारी खोजें')} value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={t('e.g. mastitis, lumpy, insurance', 'जैसे: थनैला, लम्पी, पशु बीमा')} className="pl-9" maxLength={200} />
        </div>
        <Select aria-label={t('Category', 'श्रेणी')} value={category} onChange={(e) => go(draft, e.target.value)} className="w-40">
          <option value="">{t('All', 'सभी')}</option>
          <option value="vet">{t(...CATEGORY.vet)}</option>
          <option value="schemes">{t(...CATEGORY.schemes)}</option>
        </Select>
        <Button type="submit" disabled={draft.trim().length < 2}>
          {t('Search', 'खोजें')}
        </Button>
      </form>
      <div className="flex flex-wrap gap-2">
        {EXAMPLES[lang].map((x) => (
          <button
            key={x}
            onClick={() => {
              setDraft(x)
              go(x)
            }}
            className="rounded-full border border-line px-3 py-1 text-xs text-ink-2 hover:text-ink"
          >
            {x}
          </button>
        ))}
      </div>

      {query.trim().length >= 2 ? (
        search.isLoading ? (
          <Skeleton className="h-48" />
        ) : search.isError ? (
          <ErrorState error={search.error} onRetry={() => search.refetch()} />
        ) : search.data?.results.filter((h) => lang === 'hi' || !isHindiSection(h.section)).length ? (
          <ul className="space-y-3">
            {search.data.results.filter((h) => lang === 'hi' || !isHindiSection(h.section)).map((h) => (
              <li key={h.chunk_id}>
                <Card>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-semibold text-ink">{h.title}</h3>
                    <span className="text-sm text-ink-2">› {h.section}</span>
                    <Badge tone={h.category === 'vet' ? 'accent' : 'neutral'}>{CATEGORY[h.category] ? t(...CATEGORY[h.category]) : h.category}</Badge>
                    <span className="ml-auto text-xs text-ink-2 tabular">
                      {t('score', 'स्कोर')} {h.score.toFixed(2)}
                    </span>
                  </div>
                  <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-ink">{h.text}</p>
                  <p className="mt-2 text-xs text-ink-2">
                    {t('Source', 'स्रोत')}: {h.source}
                  </p>
                </Card>
              </li>
            ))}
          </ul>
        ) : (
          <Card>
            <EmptyState title={t('Nothing found', 'कुछ नहीं मिला')} hint={t('Try other words (English or Hindi).', 'दूसरे शब्द आज़माएँ (हिंदी या अंग्रेज़ी)।')} />
          </Card>
        )
      ) : (
        <Card title={<span className="flex items-center gap-2"><BookOpen className="size-4" aria-hidden /> {t('Library', 'पुस्तकालय')}</span>} bodyClassName="p-0">
          {docs.isLoading ? (
            <Skeleton className="m-4 h-40" />
          ) : docs.isError ? (
            <ErrorState error={docs.error} onRetry={() => docs.refetch()} compact />
          ) : docs.data?.documents.length ? (
            <ul className="divide-y divide-line">
              {docs.data.documents.map((d) => (
                <li key={d.doc_id}>
                  <button className="w-full px-4 py-2.5 text-left hover:bg-surface-2" onClick={() => { setDraft(d.title); go(d.title) }}>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-ink">{d.title}</span>
                      <Badge tone={d.category === 'vet' ? 'accent' : 'neutral'}>{CATEGORY[d.category] ? t(...CATEGORY[d.category]) : d.category}</Badge>
                    </div>
                    <div className="truncate text-xs text-ink-2">{d.sections.filter((x) => lang === 'hi' || !isHindiSection(x)).join(' · ')}</div>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title={t('Knowledge base empty', 'जानकारी का भंडार खाली है')} hint={t('Run the backend once to build the index from backend/data/knowledge.', 'backend/data/knowledge से इंडेक्स बनाने के लिए बैकएंड एक बार चलाएँ।')} />
          )}
          <p className="border-t border-line px-4 py-2 text-xs text-ink-2">
            {t(
              'Demo summaries written from public extension material — verify locally. They are not a substitute for a veterinarian.',
              'डेमो सारांश सार्वजनिक विस्तार सामग्री से लिखे गए हैं — स्थानीय रूप से जाँच लें। ये पशु चिकित्सक की जगह नहीं ले सकते।',
            )}
          </p>
        </Card>
      )}
    </div>
  )
}
