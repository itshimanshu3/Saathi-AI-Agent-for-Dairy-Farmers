import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Calculator, Info } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Badge, Button, Card, EmptyState, ErrorState, Field, FormError, Input, PageHeader, Select, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { animalName, fmtNum, fmtRupees, localName, speciesLabel } from '../lib/format'
import { useAnimals } from '../lib/hooks'
import { useT } from '../lib/i18n'
import type { Feed, RationPlan } from '../lib/types'

const FEED_TYPE: Record<string, [string, string]> = {
  green: ['green fodder', 'हरा चारा'],
  dry: ['dry fodder', 'सूखा चारा'],
  concentrate: ['concentrate', 'दाना / खल'],
}

export default function RationPage() {
  const t = useT()
  const animals = useAnimals()
  const [animalId, setAnimalId] = useState('')
  const [weight, setWeight] = useState('')
  const [milk, setMilk] = useState('')
  const [fat, setFat] = useState('')
  const [months, setMonths] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const calc = useMutation({ mutationFn: (body: Record<string, unknown>) => api<RationPlan>('/ration', { body }) })

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    const body: Record<string, unknown> = {}
    if (animalId) body.animal_id = Number(animalId)
    const checks: [string, string, number, number, string][] = [
      ['weight_kg', weight, 50, 1200, t('Weight 50–1200 kg', 'वज़न 50–1200 किलो')],
      ['milk_litres', milk, 0, 40, t('Milk 0–40 L/day', 'दूध 0–40 लीटर/दिन')],
      ['fat_pct', fat, 2, 12, t('Fat 2–12%', 'फ़ैट 2–12%')],
      ['months_pregnant', months, 0, 10, t('Pregnancy 0–10 months', 'गर्भ 0–10 महीने')],
    ]
    for (const [k, v, lo, hi, msg] of checks) {
      if (v.trim() === '') continue
      const n = Number(v)
      if (!Number.isFinite(n) || n < lo || n > hi) return setErr(msg)
      body[k] = n
    }
    if (!animalId && body.weight_kg === undefined) return setErr(t('Choose an animal or enter a weight.', 'पशु चुनें या वज़न लिखें।'))
    setErr(null)
    calc.mutate(body)
  }

  const plan = calc.data
  return (
    <div className="space-y-5">
      <PageHeader
        title={t('Ration calculator', 'आहार कैलकुलेटर')}
        subtitle={t('The cheapest balanced ration from your own feed prices (NRC/ICAR-style needs, linear programming).', 'आपके चारे के दाम से सबसे सस्ता संतुलित आहार (NRC/ICAR जैसी ज़रूरतें, लीनियर प्रोग्रामिंग)।')}
      />
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <Card title={<span className="flex items-center gap-2"><Calculator className="size-4" aria-hidden /> {t('Inputs', 'जानकारी')}</span>}>
          <form onSubmit={onSubmit} noValidate className="space-y-3">
            <Field label={t('Animal', 'पशु')} htmlFor="ra-animal" hint={t('Leave blank to calculate from the values below', 'खाली छोड़ें तो नीचे लिखे आँकड़ों से हिसाब होगा')}>
              <Select id="ra-animal" value={animalId} onChange={(e) => setAnimalId(e.target.value)}>
                <option value="">{t('— Enter values —', '— खुद लिखें —')}</option>
                {animals.data
                  ?.filter((a) => a.status !== 'sold' && a.status !== 'dead')
                  .map((a) => (
                    <option key={a.id} value={a.id}>
                      {animalName(a)} ({speciesLabel(a.species)})
                    </option>
                  ))}
              </Select>
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label={t('Weight kg', 'वज़न किलो')} htmlFor="ra-w">
                <Input id="ra-w" type="number" inputMode="decimal" value={weight} onChange={(e) => setWeight(e.target.value)} placeholder={animalId ? t('from record', 'रिकॉर्ड से') : '400'} />
              </Field>
              <Field label={t('Milk L/day', 'दूध लीटर/दिन')} htmlFor="ra-m">
                <Input id="ra-m" type="number" inputMode="decimal" value={milk} onChange={(e) => setMilk(e.target.value)} placeholder={animalId ? t('7-day avg', '7 दिन का औसत') : '10'} />
              </Field>
              <Field label={t('Fat %', 'फ़ैट %')} htmlFor="ra-f">
                <Input id="ra-f" type="number" inputMode="decimal" value={fat} onChange={(e) => setFat(e.target.value)} placeholder="4.0" />
              </Field>
              <Field label={t('Months pregnant', 'गर्भ के महीने')} htmlFor="ra-p">
                <Input id="ra-p" type="number" inputMode="decimal" value={months} onChange={(e) => setMonths(e.target.value)} placeholder="0" />
              </Field>
            </div>
            <FormError error={err ?? calc.error} />
            <Button type="submit" loading={calc.isPending} className="w-full">
              {t('Calculate', 'हिसाब लगाएँ')}
            </Button>
          </form>
        </Card>
        <div className="lg:col-span-2">
          {calc.isPending ? (
            <Skeleton className="h-72" />
          ) : plan ? (
            <PlanView plan={plan} />
          ) : (
            <Card>
              <EmptyState
                title={t('Choose an animal and press Calculate', 'पशु चुनें और "हिसाब लगाएँ" दबाएँ')}
                hint={t('The result shows each feed in kg, the mineral mixture and the daily cost.', 'नतीजे में हर चारे की मात्रा (किलो), मिनरल मिक्सचर और रोज़ का खर्च दिखेगा।')}
              />
            </Card>
          )}
        </div>
      </div>
      <FeedPrices />
    </div>
  )
}

function PlanView({ plan }: { plan: RationPlan }) {
  const t = useT()
  if (!plan.feasible) {
    return (
      <Card>
        <EmptyState
          title={t('A balanced ration is not possible with the available feeds', 'मौजूद चारे से संतुलित आहार नहीं बन पाया')}
          hint={t("Mark more feeds as available in the price table (especially oil cake / grain), then try again.", 'दाम की तालिका में और चारे "मौजूद" करें (ख़ास कर खल/दाना), फिर दोबारा कोशिश करें।')}
        />
      </Card>
    )
  }
  return (
    <Card
      title={`${t('Daily ration', 'रोज़ का आहार')}${plan.inputs?.animal ? ` · ${plan.inputs.animal}` : ''}`}
      action={plan.relaxed ? <Badge tone="warning">{t('limits relaxed', 'सीमा ढीली की')}</Badge> : <Badge tone="good">{t('balanced', 'संतुलित')}</Badge>}
    >
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label={t('Cost / day', 'खर्च / दिन')} value={fmtRupees(plan.daily_cost)} />
        <Stat label={t('Cost / litre', 'खर्च / लीटर')} value={plan.cost_per_litre ? fmtRupees(plan.cost_per_litre) : '—'} />
        <Stat label={t('Protein (CP)', 'प्रोटीन (CP)')} value={t(`${fmtNum(plan.balance?.cp_pct_of_req, 0)}% of need`, `ज़रूरत का ${fmtNum(plan.balance?.cp_pct_of_req, 0)}%`)} />
        <Stat label={t('Energy (TDN)', 'ऊर्जा (TDN)')} value={t(`${fmtNum(plan.balance?.tdn_pct_of_req, 0)}% of need`, `ज़रूरत का ${fmtNum(plan.balance?.tdn_pct_of_req, 0)}%`)} />
      </div>
      <table className="mt-4 w-full text-sm">
        <thead className="text-left text-xs text-ink-2">
          <tr className="border-b border-line">
            <th className="py-2 font-medium">{t('Feed', 'चारा')}</th>
            <th className="py-2 text-right font-medium">{t('kg / day', 'किलो / दिन')}</th>
            <th className="py-2 text-right font-medium">{t('Cost', 'खर्च')}</th>
          </tr>
        </thead>
        <tbody>
          {plan.items.map((i) => (
            <tr key={i.code} className="border-b border-line">
              <td className="py-2 text-ink">
                {localName(i)} <span className="text-xs text-ink-2">· {FEED_TYPE[i.type] ? t(...FEED_TYPE[i.type]) : i.type}</span>
              </td>
              <td className="py-2 text-right text-ink tabular">{fmtNum(i.kg_as_fed)}</td>
              <td className="py-2 text-right text-ink-2 tabular">{fmtRupees(i.cost)}</td>
            </tr>
          ))}
          {plan.supplements.map((s) => (
            <tr key={s.code} className="border-b border-line">
              <td className="py-2 text-ink">{localName(s)}</td>
              <td className="py-2 text-right text-ink tabular">{s.grams} g</td>
              <td className="py-2 text-right text-ink-2 tabular">{fmtRupees(s.cost)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 text-xs text-ink-2">
        {t('Requirement', 'ज़रूरत')}: DM {fmtNum(plan.requirements.dmi_kg)} kg, CP {fmtNum(plan.requirements.cp_kg, 2)} kg, TDN {fmtNum(plan.requirements.tdn_kg)} kg
        {plan.inputs &&
          t(
            ` · for ${fmtNum(plan.inputs.weight_kg, 0)} kg, ${fmtNum(plan.inputs.milk_litres)} L/day at ${fmtNum(plan.inputs.fat_pct)}% fat`,
            ` · ${fmtNum(plan.inputs.weight_kg, 0)} किलो, ${fmtNum(plan.inputs.milk_litres)} लीटर/दिन, ${fmtNum(plan.inputs.fat_pct)}% फ़ैट के लिए`,
          )}
        .
      </p>
      <p className="mt-2 flex items-start gap-1.5 text-xs text-ink-2">
        <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
        {t(
          'Change the feed slowly over 7–10 days. This is an estimate; for high-yielding or sick animals ask an animal nutrition expert.',
          'आहार 7–10 दिन में धीरे-धीरे बदलें। यह एक अंदाज़ा है; ज़्यादा दूध वाले या बीमार पशु के लिए पशु पोषण विशेषज्ञ से सलाह लें।',
        )}
      </p>
    </Card>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-surface-2 p-3">
      <div className="text-xs text-ink-2">{label}</div>
      <div className="mt-0.5 font-semibold text-ink">{value}</div>
    </div>
  )
}

function FeedPrices() {
  const t = useT()
  const q = useQuery({ queryKey: ['feeds'], queryFn: () => api<{ feeds: Feed[] }>('/feeds') })
  return (
    <Card title={t('Your feed prices (₹/kg)', 'आपके चारे के दाम (₹/किलो)')} bodyClassName="p-0">
      {q.isLoading ? (
        <Skeleton className="m-4 h-40" />
      ) : q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} compact />
      ) : (
        <FeedTable key={q.dataUpdatedAt} feeds={q.data?.feeds ?? []} />
      )}
    </Card>
  )
}

function FeedTable({ feeds }: { feeds: Feed[] }) {
  const t = useT()
  const qc = useQueryClient()
  const [rows, setRows] = useState<Feed[]>(feeds)
  const save = useMutation({
    mutationFn: () => api('/feeds', { method: 'PUT', body: { items: rows.map((r) => ({ feed_code: r.code, price_per_kg: r.price_per_kg, available: r.available })) } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['feeds'] }),
  })
  const invalid = rows.some((r) => !Number.isFinite(r.price_per_kg) || r.price_per_kg < 0 || r.price_per_kg > 500)
  if (!rows.length) return <EmptyState title={t('Feed list empty', 'चारे की सूची खाली है')} />
  return (
        <>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-sm">
              <thead className="bg-surface-2 text-left text-xs text-ink-2">
                <tr>
                  <th className="px-4 py-2 font-medium">{t('Feed', 'चारा')}</th>
                  <th className="px-4 py-2 font-medium">{t('Type', 'प्रकार')}</th>
                  <th className="px-4 py-2 text-right font-medium">CP % / TDN %</th>
                  <th className="px-4 py-2 font-medium">{t('₹ / kg', '₹ / किलो')}</th>
                  <th className="px-4 py-2 font-medium">{t('Available', 'मौजूद')}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={r.code} className="border-t border-line">
                    <td className="px-4 py-1.5 text-ink">{localName(r)}</td>
                    <td className="px-4 py-1.5 text-ink-2">{FEED_TYPE[r.type] ? t(...FEED_TYPE[r.type]) : r.type}</td>
                    <td className="px-4 py-1.5 text-right text-ink-2 tabular">
                      {r.cp_pct} / {r.tdn_pct}
                    </td>
                    <td className="px-4 py-1.5">
                      <Input
                        aria-label={t(`Price of ${r.name_en}`, `${localName(r)} का दाम`)}
                        type="number"
                        min={0}
                        max={500}
                        step="0.5"
                        value={Number.isFinite(r.price_per_kg) ? r.price_per_kg : ''}
                        onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, price_per_kg: e.target.value === '' ? Number.NaN : Number(e.target.value) } : x)))}
                        className="w-24"
                      />
                    </td>
                    <td className="px-4 py-1.5">
                      <input
                        type="checkbox"
                        aria-label={t(`${r.name_en} available`, `${localName(r)} मौजूद है`)}
                        checked={r.available}
                        onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, available: e.target.checked } : x)))}
                        className="size-4 accent-[var(--accent)]"
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center gap-3 border-t border-line px-4 py-3">
            <Button onClick={() => save.mutate()} loading={save.isPending} disabled={invalid}>
              {t('Save prices', 'दाम सेव करें')}
            </Button>
            {invalid && <span className="text-xs text-critical">{t('Price 0–500 ₹/kg', 'दाम 0–500 ₹/किलो')}</span>}
            {save.isSuccess && <span className="text-xs text-success-text">{t('Saved ✓', 'सेव हो गया ✓')}</span>}
            <FormError error={save.error} />
          </div>
        </>
  )
}
