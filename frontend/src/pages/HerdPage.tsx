import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Search } from 'lucide-react'
import { useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Badge, Button, Card, EmptyState, ErrorState, Field, FormError, Input, Modal, PageHeader, Select, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { animalName, fmtLitres, speciesLabel, statusLabel } from '../lib/format'
import { useAnimals, useToday } from '../lib/hooks'
import { useT } from '../lib/i18n'
import type { AnimalSummary } from '../lib/types'
import { validateAnimal, type AnimalForm } from '../lib/validation'

const STATUS_FILTERS = ['all', 'milking', 'dry', 'heifer', 'calf'] as const

export default function HerdPage() {
  const t = useT()
  const q = useAnimals()
  const [filter, setFilter] = useState<(typeof STATUS_FILTERS)[number]>('all')
  const [search, setSearch] = useState('')
  const [adding, setAdding] = useState(false)

  const rows = useMemo(() => {
    const s = search.trim().toLowerCase()
    return (q.data ?? [])
      .filter((a) => filter === 'all' || a.status === filter)
      .filter((a) => !s || a.name.toLowerCase().includes(s) || a.tag_id.includes(s) || (a.name_hi ?? '').includes(search.trim()))
  }, [q.data, filter, search])

  return (
    <div>
      <PageHeader
        title={t('Herd', 'पशु')}
        subtitle={q.data ? t(`${q.data.length} animals`, `${q.data.length} पशु`) : undefined}
        actions={
          <Button onClick={() => setAdding(true)}>
            <Plus className="size-4" aria-hidden /> {t('Add animal', 'पशु जोड़ें')}
          </Button>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-2" aria-hidden />
          <Input aria-label={t('Search by name or tag', 'नाम या टैग से खोजें')} placeholder={t('Name or tag number', 'नाम या टैग नंबर')} value={search} onChange={(e) => setSearch(e.target.value)} className="pl-9" />
        </div>
        <div className="flex flex-wrap gap-1" role="group" aria-label={t('Filter by status', 'हालत से छाँटें')}>
          {STATUS_FILTERS.map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              aria-pressed={filter === f}
              className={`min-h-9 rounded-full border px-3 text-sm ${filter === f ? 'border-accent bg-accent-soft text-ink' : 'border-line text-ink-2 hover:text-ink'}`}
            >
              {f === 'all' ? t('All', 'सभी') : statusLabel(f)}
            </button>
          ))}
        </div>
      </div>

      {q.isLoading ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <Skeleton key={i} className="h-32" />
          ))}
        </div>
      ) : q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} />
      ) : !q.data?.length ? (
        <Card>
          <EmptyState
            title={t('No animals yet', 'अभी कोई पशु नहीं')}
            hint={t('Add your first animal — you need its 12-digit Bharat Pashudhan tag number.', 'अपना पहला पशु जोड़ें — 12 अंकों का भारत पशुधन टैग नंबर चाहिए।')}
            action={<Button onClick={() => setAdding(true)}>{t('Add animal', 'पशु जोड़ें')}</Button>}
          />
        </Card>
      ) : !rows.length ? (
        <Card>
          <EmptyState title={t('No match', 'कुछ नहीं मिला')} hint={t('Try a different filter or search.', 'फ़िल्टर या खोज बदलकर देखें।')} />
        </Card>
      ) : (
        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {rows.map((a) => (
            <AnimalCard key={a.id} a={a} />
          ))}
        </ul>
      )}
      <AddAnimalModal open={adding} onClose={() => setAdding(false)} />
    </div>
  )
}

function AnimalCard({ a }: { a: AnimalSummary }) {
  const t = useT()
  const drop = a.milk_yesterday != null && a.milk_avg_7d ? (a.milk_avg_7d - a.milk_yesterday) / a.milk_avg_7d : 0
  return (
    <li>
      <Link to={`/herd/${a.id}`} className="block rounded-xl border border-line bg-surface p-4 transition-colors hover:border-accent">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="font-semibold text-ink">{animalName(a)}</div>
            <div className="text-xs text-ink-2">
              {speciesLabel(a.species)} · {a.breed}
            </div>
          </div>
          <Badge tone={a.status === 'milking' ? 'accent' : 'neutral'}>{statusLabel(a.status)}</Badge>
        </div>
        <div className="mt-3 flex items-end justify-between text-sm">
          <div>
            <div className="text-xs text-ink-2">{t('Yesterday', 'कल')}</div>
            <div className="font-medium text-ink tabular">{fmtLitres(a.milk_yesterday)}</div>
          </div>
          <div className="text-right">
            <div className="text-xs text-ink-2">{t('7-day avg', '7 दिन का औसत')}</div>
            <div className="text-ink tabular">{fmtLitres(a.milk_avg_7d)}</div>
          </div>
        </div>
        <div className="mt-2 flex flex-wrap gap-1">
          {a.is_pregnant && <Badge tone="good">{t('Pregnant', 'गाभिन')}</Badge>}
          {drop >= 0.2 && <Badge tone="critical">↓ {t('milk', 'दूध')} {Math.round(drop * 100)}%</Badge>}
        </div>
        <div className="mt-2 text-[11px] text-ink-2 tabular">{t('Tag', 'टैग')} {a.tag_id}</div>
      </Link>
    </li>
  )
}

const EMPTY: AnimalForm = { name: '', tag_id: '', species: 'cow', breed: 'Crossbred', status: 'milking', lactation_number: '1', weight_kg: '350', date_of_birth: '', last_calving_date: '' }

function AddAnimalModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const t = useT()
  const qc = useQueryClient()
  const nav = useNavigate()
  const today = useToday()
  const [f, setF] = useState<AnimalForm>(EMPTY)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) => api<AnimalSummary>('/animals', { body }),
    onSuccess: (a) => {
      qc.invalidateQueries({ queryKey: ['animals'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      setF(EMPTY)
      onClose()
      nav(`/herd/${a.id}`)
    },
  })
  const set = (k: keyof AnimalForm) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    const errs = validateAnimal(f, today)
    setErrors(errs)
    if (Object.keys(errs).length) return
    create.mutate({
      name: f.name.trim(),
      tag_id: f.tag_id,
      species: f.species,
      breed: f.breed.trim() || 'Crossbred',
      status: f.status,
      lactation_number: Number(f.lactation_number),
      weight_kg: Number(f.weight_kg),
      date_of_birth: f.date_of_birth || null,
      last_calving_date: f.last_calving_date || null,
    })
  }

  return (
    <Modal open={open} title={t('Add animal', 'नया पशु जोड़ें')} onClose={onClose}>
      <form onSubmit={onSubmit} noValidate className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <Field label={t('Name', 'नाम')} htmlFor="a-name" error={errors.name}>
            <Input id="a-name" value={f.name} onChange={set('name')} maxLength={60} aria-invalid={!!errors.name} />
          </Field>
          <Field label={t('Ear-tag (12 digits)', 'ईयर-टैग (12 अंक)')} htmlFor="a-tag" error={errors.tag_id}>
            <Input id="a-tag" inputMode="numeric" value={f.tag_id} onChange={(e) => setF({ ...f, tag_id: e.target.value.replace(/\D/g, '').slice(0, 12) })} aria-invalid={!!errors.tag_id} />
          </Field>
          <Field label={t('Species', 'प्रजाति')} htmlFor="a-species">
            <Select id="a-species" value={f.species} onChange={set('species')}>
              <option value="cow">{speciesLabel('cow')}</option>
              <option value="buffalo">{speciesLabel('buffalo')}</option>
            </Select>
          </Field>
          <Field label={t('Breed', 'नस्ल')} htmlFor="a-breed">
            <Input id="a-breed" value={f.breed} onChange={set('breed')} maxLength={60} />
          </Field>
          <Field label={t('Status', 'हालत')} htmlFor="a-status">
            <Select id="a-status" value={f.status} onChange={set('status')}>
              {['milking', 'dry', 'heifer', 'calf'].map((s) => (
                <option key={s} value={s}>
                  {statusLabel(s)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('Lactation no.', 'ब्यांत नं.')} htmlFor="a-lac" error={errors.lactation_number}>
            <Input id="a-lac" type="number" min={0} max={15} value={f.lactation_number} onChange={set('lactation_number')} />
          </Field>
          <Field label={t('Weight (kg)', 'वज़न (किलो)')} htmlFor="a-wt" error={errors.weight_kg}>
            <Input id="a-wt" type="number" min={20} max={1200} value={f.weight_kg} onChange={set('weight_kg')} />
          </Field>
          <Field label={t('Date of birth', 'जन्म तिथि')} htmlFor="a-dob" error={errors.date_of_birth}>
            <Input id="a-dob" type="date" max={today} value={f.date_of_birth} onChange={set('date_of_birth')} />
          </Field>
          <Field label={t('Last calving', 'पिछला ब्यांत')} htmlFor="a-calv" error={errors.last_calving_date}>
            <Input id="a-calv" type="date" max={today} value={f.last_calving_date} onChange={set('last_calving_date')} />
          </Field>
        </div>
        <FormError error={create.error} />
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            {t('Cancel', 'रद्द करें')}
          </Button>
          <Button type="submit" loading={create.isPending}>
            {t('Save', 'सेव करें')}
          </Button>
        </div>
      </form>
    </Modal>
  )
}
