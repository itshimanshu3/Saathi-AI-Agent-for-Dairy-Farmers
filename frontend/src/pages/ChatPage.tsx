import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { BookOpen, Camera, ChevronDown, Mic, MicOff, Phone, SendHorizontal, Volume2 } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, ErrorState, Spinner, UrgencyBadge } from '../components/ui'
import { api } from '../lib/api'
import { fmtDateTime, routeLabel } from '../lib/format'
import { useLang, useT } from '../lib/i18n'
import { currentLang, tr } from '../lib/lang'
import { speak, speechOutputSupported, stopSpeaking, useSpeechInput } from '../lib/speech'
import type { ChatAction, ChatReply, Citation, HistoryMessage, SystemStatus } from '../lib/types'

const MAX_LEN = 1000

const SUGGESTIONS = {
  en: [
    'Gauri gave 6 litres this morning',
    'Bhuri is not eating',
    "When is Lakshmi's next heat?",
    'Which vaccines are due?',
    "This month's earnings",
    'How to prevent lumpy skin disease?',
  ],
  hi: [
    'गौरी ने आज सुबह 6 लीटर दूध दिया',
    'भूरी चारा नहीं खा रही',
    'लक्ष्मी की अगली गर्मी कब है?',
    'कौन से टीके बाकी हैं?',
    'इस महीने की कमाई कितनी हुई',
    'लम्पी से कैसे बचाएँ?',
  ],
}

/** Quick answers to Saathi's yes/no questions, as the farmer would type them. */
const QUICK = {
  en: { yes: 'yes', no: 'no', unsure: 'not sure', yesLabel: 'Yes', noLabel: 'No', unsureLabel: "Don't know" },
  hi: { yes: 'हाँ', no: 'नहीं', unsure: 'पता नहीं', yesLabel: 'हाँ', noLabel: 'नहीं', unsureLabel: 'पता नहीं' },
}

export interface ChatItem {
  key: string
  role: 'user' | 'assistant' | 'system'
  text: string
  at?: string
  route?: string | null
  intent?: string | null
  mode?: string | null
  actions?: ChatAction[]
  citations?: Citation[]
  steps?: Record<string, unknown>[]
  runId?: number | null
  pending?: 'confirm' | 'triage' | null
}

function fromHistory(m: HistoryMessage): ChatItem {
  const meta = m.meta as { route?: string; intent?: string; mode?: string; actions?: ChatAction[]; citations?: Citation[] }
  return {
    key: `h${m.id}`,
    role: m.role,
    text: m.content,
    at: m.created_at,
    route: meta.route,
    intent: meta.intent,
    mode: meta.mode,
    actions: meta.actions ?? [],
    citations: meta.citations ?? [],
  }
}

function fromReply(r: ChatReply, key: string): ChatItem {
  return {
    key,
    role: 'assistant',
    text: r.reply,
    at: r.at,
    route: r.route,
    intent: r.intent,
    mode: r.mode,
    actions: r.actions,
    citations: r.citations,
    steps: r.steps,
    runId: r.run_id,
    pending: r.pending,
  }
}

export default function ChatPage() {
  // gcTime 0: history is re-read on every visit, so messages sent last time are never missing
  const t = useT()
  const history = useQuery({ queryKey: ['chat-history'], queryFn: () => api<HistoryMessage[]>('/chat/history?limit=60'), gcTime: 0, staleTime: 0 })
  if (history.isLoading) return <Spinner label={t('Loading the conversation…', 'बातचीत लोड हो रही है…')} />
  if (history.isError) return <ErrorState error={history.error} onRetry={() => history.refetch()} />
  return <ChatView initial={history.data ?? []} />
}

function ChatView({ initial }: { initial: HistoryMessage[] }) {
  const t = useT()
  const lang = useLang()
  const qc = useQueryClient()
  const status = useQuery({ queryKey: ['system-status'], queryFn: () => api<SystemStatus>('/system/status'), staleTime: 60_000 })
  const [items, setItems] = useState<ChatItem[]>(() => initial.map(fromHistory))
  const [text, setText] = useState('')
  const listRef = useRef<HTMLDivElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const seq = useRef(0)

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' })
  }, [items])

  const send = useMutation({
    mutationFn: (msg: string) => api<ChatReply>('/chat', { body: { text: msg } }),
    onMutate: (msg) => {
      seq.current += 1
      setItems((prev) => [...prev, { key: `u${seq.current}`, role: 'user', text: msg }])
    },
    onSuccess: (r) => {
      seq.current += 1
      setItems((prev) => [...prev, fromReply(r, `a${seq.current}`)])
      if (r.actions.some((a) => a.type === 'saved' || a.type === 'urgency')) {
        for (const k of ['dashboard', 'animals', 'animal', 'milk', 'reminders']) qc.invalidateQueries({ queryKey: [k] })
      }
      qc.invalidateQueries({ queryKey: ['agent-runs'] })
    },
    onError: (e: Error) => {
      seq.current += 1
      setItems((prev) => [...prev, { key: `e${seq.current}`, role: 'system', text: t(`Message not sent: ${e.message}`, `संदेश नहीं गया: ${e.message}`) }])
    },
  })

  const image = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData()
      fd.append('image', file)
      return api<{ available: boolean; label?: string; confidence?: number; note?: string; message?: string }>('/chat/image', { body: fd })
    },
    onSuccess: (r) => {
      seq.current += 1
      const msg = r.available
        ? `${t('Photo check', 'फ़ोटो जाँच')}: ${r.label} (${Math.round((r.confidence ?? 0) * 100)}%). ${r.note ?? ''}`
        : t('Photo checking is not turned on yet. Please describe the signs in words.', 'फ़ोटो जाँच अभी चालू नहीं है। लक्षण लिखकर बताएँ।')
      setItems((prev) => [...prev, { key: `i${seq.current}`, role: 'system', text: msg }])
    },
    onError: (e: Error) => {
      seq.current += 1
      setItems((prev) => [...prev, { key: `ie${seq.current}`, role: 'system', text: t(`Photo upload failed: ${e.message}`, `फ़ोटो अपलोड नहीं हुई: ${e.message}`) }])
    },
  })

  const submit = useCallback(
    (msg: string) => {
      const m = msg.trim()
      if (!m || send.isPending) return
      send.mutate(m.slice(0, MAX_LEN))
      setText('')
    },
    [send],
  )

  const mic = useSpeechInput(useCallback((heard: string) => setText((prev) => (prev ? `${prev} ${heard}` : heard)), []), lang)

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submit(text)
    }
  }

  const lastAssistant = useMemo(() => [...items].reverse().find((i) => i.role === 'assistant'), [items])
  const llm = status.data?.llm

  return (
    <div className="flex h-[calc(100dvh-5.5rem)] flex-col lg:h-[calc(100dvh-2.5rem)]">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-semibold text-ink">Saathi</h1>
        <span className="text-sm text-ink-2">{t('· Type or speak in English or Hindi', '· हिंदी या अंग्रेज़ी में लिखें या बोलें')}</span>
        <span className="ml-auto flex items-center gap-2">
          {llm && (
            <Badge tone={llm.provider === 'groq' ? 'accent' : 'neutral'}>
              {llm.provider === 'groq' ? `Groq · ${llm.model}` : t('Offline rules mode', 'ऑफ़लाइन नियम मोड')}
            </Badge>
          )}
        </span>
      </div>

      <div ref={listRef} className="flex-1 space-y-3 overflow-y-auto rounded-xl border border-line bg-surface p-3 sm:p-4" aria-live="polite" aria-label={t('Conversation', 'बातचीत')}>
        {!items.length ? (
          <div className="flex h-full flex-col items-center justify-center gap-4 text-center">
            <p className="max-w-md text-sm text-ink-2">
              {t(
                'Record milk, describe a sick animal, or ask about vaccines, heat or earnings. Saathi does not suggest medicines or doses — in an emergency call',
                'दूध लिखवाइए, पशु की तकलीफ़ बताइए, या टीके/गर्मी/कमाई पूछिए। साथी दवा या खुराक नहीं बताता — इमरजेंसी में',
              )}{' '}
              <a href="tel:1962" className="font-medium text-ink underline">
                1962
              </a>
              {t('.', ' पर कॉल करें।')}
            </p>
            <div className="flex flex-wrap justify-center gap-2">
              {SUGGESTIONS[lang].map((s) => (
                <button key={s} onClick={() => submit(s)} className="rounded-full border border-line px-3 py-1.5 text-sm text-ink hover:bg-surface-2">
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          items.map((m) => <Bubble key={m.key} m={m} isLast={m === lastAssistant} busy={send.isPending} onQuick={submit} />)
        )}
        {send.isPending && (
          <div className="flex items-center gap-2 text-sm text-ink-2" role="status">
            <span className="inline-flex gap-1">
              <span className="size-1.5 animate-bounce rounded-full bg-ink-2" />
              <span className="size-1.5 animate-bounce rounded-full bg-ink-2 [animation-delay:120ms]" />
              <span className="size-1.5 animate-bounce rounded-full bg-ink-2 [animation-delay:240ms]" />
            </span>
            {t('Saathi is thinking…', 'साथी सोच रहा है…')}
          </div>
        )}
      </div>

      <form
        className="mt-3 flex items-end gap-2"
        onSubmit={(e: FormEvent) => {
          e.preventDefault()
          submit(text)
        }}
      >
        <input
          ref={fileRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) image.mutate(f)
            e.target.value = ''
          }}
        />
        <Button type="button" variant="secondary" className="px-3" onClick={() => fileRef.current?.click()} aria-label={t('Send a photo (image check)', 'फ़ोटो भेजें (फ़ोटो जाँच)')} title={t('Photo check', 'फ़ोटो जाँच')} loading={image.isPending}>
          {!image.isPending && <Camera className="size-4" />}
        </Button>
        <Button
          type="button"
          variant={mic.listening ? 'danger' : 'secondary'}
          className="px-3"
          onClick={mic.listening ? mic.stop : mic.start}
          disabled={!mic.supported}
          aria-pressed={mic.listening}
          aria-label={mic.listening ? t('Stop listening', 'सुनना बंद करें') : t('Speak to type (English voice input)', 'बोलकर लिखें (हिंदी में बोलें)')}
          title={mic.supported ? t('Speak in English', 'हिंदी में बोलें') : t('Voice input is not supported in this browser', 'इस ब्राउज़र में आवाज़ से लिखना उपलब्ध नहीं')}
        >
          {mic.listening ? <MicOff className="size-4" /> : <Mic className="size-4" />}
        </Button>
        <div className="relative flex-1">
          <label htmlFor="chat-input" className="sr-only">
            {t('Type a message', 'संदेश लिखें')}
          </label>
          <textarea
            id="chat-input"
            rows={1}
            value={mic.listening && mic.interim ? `${text} ${mic.interim}`.trim() : text}
            onChange={(e) => setText(e.target.value.slice(0, MAX_LEN))}
            onKeyDown={onKey}
            placeholder={mic.listening ? t('Listening…', 'सुन रहा हूँ…') : t('Type… e.g. "Gauri gave 6 litres"', 'लिखें… जैसे "गौरी ने 6 लीटर दिया"')}
            className="max-h-32 min-h-10 w-full resize-none rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
          />
          {text.length > MAX_LEN - 100 && <span className="absolute bottom-1 right-2 text-[10px] text-ink-2">{text.length}/{MAX_LEN}</span>}
        </div>
        <Button type="submit" disabled={!text.trim()} loading={send.isPending} aria-label={t('Send', 'भेजें')}>
          {!send.isPending && <SendHorizontal className="size-4" />}
        </Button>
      </form>
      {mic.error && (
        <p className="mt-1 text-xs text-critical" role="alert">
          {mic.error}
        </p>
      )}
    </div>
  )
}

export function Bubble({ m, isLast, busy, onQuick }: { m: ChatItem; isLast: boolean; busy: boolean; onQuick: (t: string) => void }) {
  const [open, setOpen] = useState(false)
  const lang = currentLang() // the chat page re-renders bubbles when the language changes
  const t = (en: string, hi: string) => tr(lang, en, hi)
  const quick = QUICK[lang]
  if (m.role === 'user') {
    return (
      <div className="flex justify-end" data-role="user">
        <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-accent px-3.5 py-2 text-sm text-on-accent">{m.text}</div>
      </div>
    )
  }
  if (m.role === 'system') {
    return (
      <div className="mx-auto max-w-[90%] rounded-lg bg-surface-2 px-3 py-2 text-center text-xs text-ink-2" role="note" data-role="system">
        {m.text}
      </div>
    )
  }
  const urgency = m.actions?.find((a) => a.type === 'urgency') as { level: string; call: string | null } | undefined
  const confirm = m.actions?.some((a) => a.type === 'confirm')
  const yesNo = m.actions?.some((a) => a.type === 'yes_no')
  const saved = m.actions?.find((a) => a.type === 'saved') as { count: number } | undefined
  const showButtons = isLast && (confirm || yesNo)
  return (
    <div className="flex justify-start" data-role="assistant">
      <div className={clsx('max-w-[90%] space-y-2 rounded-2xl rounded-bl-md border px-3.5 py-2.5 text-sm text-ink sm:max-w-[80%]', urgency?.level === 'emergency' ? 'border-critical bg-critical-soft' : 'border-line bg-surface-2')}>
        {urgency && (
          <div className="flex flex-wrap items-center gap-2">
            <UrgencyBadge level={urgency.level} showHint />
          </div>
        )}
        <div className="whitespace-pre-wrap leading-relaxed">{m.text}</div>
        {urgency && (urgency.level === 'emergency' || urgency.call) && (
          <a href="tel:1962" className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-critical px-4 text-sm font-semibold text-white">
            <Phone className="size-4" aria-hidden /> {t('Call 1962 (animal ambulance)', '1962 पर कॉल करें (पशु एम्बुलेंस)')}
          </a>
        )}
        {saved && <Badge tone="good">✓ {t(`${saved.count} record saved`, `${saved.count} रिकॉर्ड सेव हुआ`)}</Badge>}
        {showButtons && (
          <div className="flex gap-2 pt-1">
            <Button className="min-h-9 px-5" onClick={() => onQuick(quick.yes)} disabled={busy}>
              {quick.yesLabel}
            </Button>
            <Button variant="secondary" className="min-h-9 px-5" onClick={() => onQuick(quick.no)} disabled={busy}>
              {quick.noLabel}
            </Button>
            {yesNo && (
              <Button variant="ghost" className="min-h-9 px-3" onClick={() => onQuick(quick.unsure)} disabled={busy}>
                {quick.unsureLabel}
              </Button>
            )}
          </div>
        )}
        {!!m.citations?.length && (
          <div className="flex flex-wrap items-center gap-1.5 border-t border-line pt-2 text-xs text-ink-2">
            <BookOpen className="size-3.5" aria-hidden />
            {t('Source:', 'स्रोत:')}
            {m.citations.map((c) => (
              <Link key={c.chunk_id} to={`/knowledge?q=${encodeURIComponent(c.title)}`} className="underline underline-offset-2" title={c.source}>
                {c.title} › {c.section}
              </Link>
            ))}
          </div>
        )}
        <div className="flex items-center gap-2 text-[11px] text-ink-2">
          {m.at && <span>{fmtDateTime(m.at)}</span>}
          {speechOutputSupported() && (
            <button
              className="inline-flex items-center gap-1 rounded px-1 hover:text-ink"
              onClick={() => {
                stopSpeaking()
                speak(m.text)
              }}
              aria-label={t('Read aloud', 'सुनें')}
              title={t('Read aloud', 'पढ़कर सुनाएँ')}
            >
              <Volume2 className="size-3.5" />
            </button>
          )}
          {(m.route || m.steps) && (
            <button className="ml-auto inline-flex items-center gap-0.5 rounded px-1 hover:text-ink" onClick={() => setOpen(!open)} aria-expanded={open}>
              {t('Details', 'विवरण')} <ChevronDown className={clsx('size-3 transition-transform', open && 'rotate-180')} />
            </button>
          )}
        </div>
        {open && (
          <div className="rounded-lg bg-surface p-2 text-xs text-ink-2">
            <div>
              {t('Route', 'रास्ता')}: <span className="text-ink">{m.route ? routeLabel(m.route, lang) : '—'}</span> · {t('Intent', 'इरादा')}: <span className="text-ink">{m.intent ?? '—'}</span> · {t('Mode', 'मोड')}:{' '}
              <span className="text-ink">{m.mode ?? '—'}</span>
              {m.runId && (
                <>
                  {' '}
                  ·{' '}
                  <Link to={`/agent?run=${m.runId}`} className="underline">
                    {t('run', 'रन')} #{m.runId}
                  </Link>
                </>
              )}
            </div>
            {m.steps && (
              <ol className="mt-1 list-decimal space-y-0.5 pl-4">
                {m.steps.slice(0, 12).map((s, i) => (
                  <li key={i}>
                    <span className="text-ink">{String(s.type)}</span>
                    {s.name ? ` · ${String(s.name)}` : ''}
                    {s.intent ? ` · ${String(s.intent)}` : ''}
                    {s.route ? ` · ${String(s.route)}` : ''}
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
