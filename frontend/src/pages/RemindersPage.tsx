import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, Check, Plus, RotateCcw, X } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, Card, EmptyState, ErrorState, Field, FormError, Input, Modal, PageHeader, Select, Skeleton, StatusDot, Tabs } from '../components/ui'
import { api } from '../lib/api'
import { animalName, fmtDate, fmtDateTime, relativeDay } from '../lib/format'
import { useAnimals, useToday } from '../lib/hooks'
import { useT } from '../lib/i18n'
import type { Alert, Reminder } from '../lib/types'

type StatusFilter = 'pending' | 'done' | 'dismissed' | 'all'

const KIND_LABEL: Record<string, [string, string]> = {
  vaccination: ['Vaccine', 'टीका'],
  deworming: ['Deworming', 'कृमिनाशक'],
  heat: ['Heat', 'गर्मी'],
  pregnancy_check: ['Pregnancy check', 'गाभिन जाँच'],
  dry_off: ['Dry-off', 'दूध सुखाना'],
  calving: ['Calving', 'ब्याना'],
  follow_up: ['Health follow-up', 'सेहत का हाल'],
  custom: ['My reminder', 'मेरी याद'],
}

const ALERT_KIND: Record<string, [string, string]> = {
  yield_drop: ['milk drop', 'दूध में गिरावट'],
  heat_stress: ['heat stress', 'गर्मी का तनाव'],
  missing_records: ['missing records', 'रिकॉर्ड छूटे'],
}

const SEVERITY: Record<string, [string, string]> = {
  high: ['high', 'ज़्यादा'],
  medium: ['medium', 'मध्यम'],
  low: ['low', 'कम'],
}

export default function RemindersPage() {
  const t = useT()
  const [status, setStatus] = useState<StatusFilter>('pending')
  const [adding, setAdding] = useState(false)
  const today = useToday()
  const qc = useQueryClient()
  const reminders = useQuery({ queryKey: ['reminders', status], queryFn: () => api<Reminder[]>(`/reminders?status=${status}`) })
  const alerts = useQuery({ queryKey: ['alerts'], queryFn: () => api<Alert[]>('/alerts') })

  const act = useMutation({
    mutationFn: ({ id, action }: { id: number; action: 'done' | 'dismiss' | 'reopen' }) => api(`/reminders/${id}/${action}`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['reminders'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
  const ack = useMutation({
    mutationFn: (id: number) => api(`/alerts/${id}/ack`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['alerts'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('Reminders & alerts', 'याद-दिहानी और अलर्ट')}
        subtitle={t(
          'Vaccines, heat, pregnancy checks and health follow-ups — the app makes them itself, and you can add your own.',
          'टीके, गर्मी, गाभिन जाँच और बीमारी के बाद का हाल — ऐप खुद बनाता है, आप भी जोड़ सकते हैं।',
        )}
        actions={
          <Button onClick={() => setAdding(true)}>
            <Plus className="size-4" aria-hidden /> {t('Add reminder', 'याद जोड़ें')}
          </Button>
        }
      />

      <Card title={<span className="flex items-center gap-2"><Bell className="size-4" aria-hidden /> {t('Alerts', 'अलर्ट')}</span>}>
        {alerts.isLoading ? (
          <Skeleton className="h-16" />
        ) : alerts.isError ? (
          <ErrorState error={alerts.error} onRetry={() => alerts.refetch()} compact />
        ) : alerts.data?.length ? (
          <ul className="divide-y divide-line">
            {alerts.data.map((a) => (
              <li key={a.id} className="flex items-start gap-3 py-2.5">
                <span className="mt-0.5">
                  <StatusDot tone={a.severity === 'high' ? 'critical' : a.severity === 'medium' ? 'serious' : 'warning'} />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="text-sm text-ink">{a.message}</div>
                  <div className="text-xs text-ink-2">
                    {ALERT_KIND[a.kind] ? t(...ALERT_KIND[a.kind]) : a.kind.replaceAll('_', ' ')} · {SEVERITY[a.severity] ? t(...SEVERITY[a.severity]) : a.severity} · {fmtDateTime(a.created_at)}
                    {a.animal_id && (
                      <>
                        {' '}
                        · <Link to={`/herd/${a.animal_id}`} className="underline">{a.animal_name}</Link>
                      </>
                    )}
                  </div>
                </div>
                <Button variant="secondary" className="min-h-8 px-2.5 text-xs" onClick={() => ack.mutate(a.id)} loading={ack.isPending && ack.variables === a.id}>
                  {t('Seen', 'देख लिया')}
                </Button>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState
            title={t('No new alerts', 'कोई नया अलर्ट नहीं')}
            hint={t('Alerts come from the 6 AM morning digest (milk drops, heat stress, missing records).', 'अलर्ट सुबह 6 बजे की खबर से आते हैं (दूध में गिरावट, गर्मी का तनाव, छूटे रिकॉर्ड)।')}
          />
        )}
      </Card>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <Tabs
          value={status}
          onChange={setStatus}
          items={[
            { value: 'pending', label: t('Pending', 'बाकी') },
            { value: 'done', label: t('Done', 'हो गए') },
            { value: 'dismissed', label: t('Dismissed', 'हटाए गए') },
            { value: 'all', label: t('All', 'सभी') },
          ]}
        />
      </div>

      <Card bodyClassName="p-0">
        {reminders.isLoading ? (
          <div className="space-y-2 p-4">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-12" />
            ))}
          </div>
        ) : reminders.isError ? (
          <ErrorState error={reminders.error} onRetry={() => reminders.refetch()} />
        ) : reminders.data?.length ? (
          <ul className="divide-y divide-line">
            {reminders.data.map((r) => {
              const overdue = r.status === 'pending' && r.due_date < today
              return (
                <li key={r.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-ink">{r.title}</span>
                      <Badge>{KIND_LABEL[r.kind] ? t(...KIND_LABEL[r.kind]) : r.kind}</Badge>
                      {overdue && (
                        <Badge tone="critical">
                          <StatusDot tone="critical" /> {t('Overdue', 'बाकी')}
                        </Badge>
                      )}
                    </div>
                    <div className="text-xs text-ink-2">
                      {fmtDate(r.due_date, { withYear: true })} · {relativeDay(r.due_date, today)}
                      {r.detail ? ` · ${r.detail}` : ''}
                    </div>
                  </div>
                  {r.status === 'pending' ? (
                    <div className="flex gap-2">
                      <Button variant="secondary" className="min-h-8 px-2.5 text-xs" onClick={() => act.mutate({ id: r.id, action: 'done' })} aria-label={t(`Done: ${r.title}`, `हो गया: ${r.title}`)}>
                        <Check className="size-3.5" aria-hidden /> {t('Done', 'हो गया')}
                      </Button>
                      <Button variant="ghost" className="min-h-8 px-2.5 text-xs" onClick={() => act.mutate({ id: r.id, action: 'dismiss' })} aria-label={t(`Dismiss: ${r.title}`, `हटाएँ: ${r.title}`)}>
                        <X className="size-3.5" aria-hidden /> {t('Dismiss', 'हटाएँ')}
                      </Button>
                    </div>
                  ) : (
                    <Button variant="ghost" className="min-h-8 px-2.5 text-xs" onClick={() => act.mutate({ id: r.id, action: 'reopen' })}>
                      <RotateCcw className="size-3.5" aria-hidden /> {t('Reopen', 'फिर खोलें')}
                    </Button>
                  )}
                </li>
              )
            })}
          </ul>
        ) : (
          <EmptyState
            title={status === 'pending' ? t('All done', 'सब काम हो गए') : t('Nothing found', 'कुछ नहीं मिला')}
            hint={status === 'pending' ? t('No pending reminders.', 'कोई काम बाकी नहीं।') : undefined}
          />
        )}
      </Card>
      {act.isError && <p className="text-sm text-critical">{(act.error as Error).message}</p>}
      <AddReminder open={adding} onClose={() => setAdding(false)} />
    </div>
  )
}

function AddReminder({ open, onClose }: { open: boolean; onClose: () => void }) {
  const t = useT()
  const qc = useQueryClient()
  const animals = useAnimals()
  const today = useToday()
  const [title, setTitle] = useState('')
  const [date, setDate] = useState(today)
  const [animalId, setAnimalId] = useState('')
  const [detail, setDetail] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: (body: Record<string, unknown>) => api('/reminders', { body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['reminders'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      setTitle('')
      setDetail('')
      onClose()
    },
  })
  function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (title.trim().length < 2) return setErr(t('Write what to remind you about.', 'क्या याद दिलाना है, लिखें।'))
    if (!date) return setErr(t('Choose a date.', 'तारीख चुनें।'))
    setErr(null)
    m.mutate({ title: title.trim(), due_date: date, animal_id: animalId ? Number(animalId) : null, detail: detail.trim() || null })
  }
  return (
    <Modal open={open} title={t('New reminder', 'नई याद')} onClose={onClose}>
      <form onSubmit={onSubmit} noValidate className="space-y-3">
        <Field label={t('What should I remind you about?', 'क्या याद दिलाना है?')} htmlFor="r-title" error={err}>
          <Input id="r-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} placeholder={t("e.g. Gauri's pregnancy check", 'जैसे: गौरी की गाभिन जाँच')} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t('Date', 'तारीख')} htmlFor="r-date">
            <Input id="r-date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
          </Field>
          <Field label={t('Animal (optional)', 'पशु (ज़रूरी नहीं)')} htmlFor="r-animal">
            <Select id="r-animal" value={animalId} onChange={(e) => setAnimalId(e.target.value)}>
              <option value="">{t('— All animals —', '— सभी पशु —')}</option>
              {animals.data?.map((a) => (
                <option key={a.id} value={a.id}>
                  {animalName(a)}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <Field label={t('Note (optional)', 'नोट (ज़रूरी नहीं)')} htmlFor="r-detail">
          <Input id="r-detail" value={detail} onChange={(e) => setDetail(e.target.value)} maxLength={1000} />
        </Field>
        <FormError error={m.error} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            {t('Cancel', 'रद्द करें')}
          </Button>
          <Button type="submit" loading={m.isPending}>
            {t('Save', 'सेव करें')}
          </Button>
        </div>
      </form>
    </Modal>
  )
}
