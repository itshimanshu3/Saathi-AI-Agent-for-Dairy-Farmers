// Formatting and label helpers. Dates arrive as ISO strings ("2026-12-08"); we never trust the browser clock
// for "today" (the backend's date is the source of truth, see Dashboard.today). Words follow the screen
// language (English or Hindi, see lang.ts); numbers use 0-9 digits in both.

import { localeOf, pick, tr, currentLang, type Lang } from './lang'

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })
const num1 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 1 })

export const fmtRupees = (v: number | null | undefined) => (v == null || Number.isNaN(v) ? '—' : inr.format(v))
export const fmtLitres = (v: number | null | undefined) => (v == null || Number.isNaN(v) ? '—' : `${num1.format(v)} L`)
export const fmtNum = (v: number | null | undefined, digits = 1) =>
  v == null || Number.isNaN(v) ? '—' : new Intl.NumberFormat('en-IN', { maximumFractionDigits: digits }).format(v)
export const fmtPct = (v: number | null | undefined, digits = 0) =>
  v == null || Number.isNaN(v) ? '—' : `${(v * 100).toFixed(digits)}%`

function parseISODate(iso: string): Date {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return new Date(Date.UTC(y, (m ?? 1) - 1, d ?? 1))
}

/** The farm's timezone: the backend's "today" and every timestamp shown is in India time. */
export const FARM_TZ = 'Asia/Kolkata'

export function fmtDate(iso: string | null | undefined, opts: { withYear?: boolean } = {}): string {
  if (!iso) return '—'
  const d = parseISODate(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString(localeOf(), { day: 'numeric', month: 'short', year: opts.withYear ? 'numeric' : undefined, timeZone: 'UTC' })
}

export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString(localeOf(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: FARM_TZ })
}

/** Whole days from `from` to `to` (both ISO dates). Positive when `to` is later. */
export function daysBetween(from: string, to: string): number {
  return Math.round((parseISODate(to).getTime() - parseISODate(from).getTime()) / 86_400_000)
}

export function relativeDay(iso: string | null | undefined, today: string, lang: Lang = currentLang()): string {
  if (!iso) return '—'
  const n = daysBetween(today, iso)
  if (n === 0) return tr(lang, 'today', 'आज')
  if (n === 1) return tr(lang, 'tomorrow', 'कल')
  if (n === -1) return tr(lang, 'yesterday', 'कल (बीता)')
  return n > 0 ? tr(lang, `in ${n} days`, `${n} दिन में`) : tr(lang, `${-n} days ago`, `${-n} दिन पहले`)
}

type Pair = readonly [string, string]

export const SYMPTOM_LABELS: Record<string, Pair> = {
  not_eating: ['Not eating', 'चारा नहीं खा रही'],
  not_eating_short: ['For a few hours', 'कुछ घंटों से'],
  duration_over_1_day: ['More than 1 day', '1 दिन से ज़्यादा'],
  fever: ['Fever', 'बुखार'],
  high_fever: ['High fever', 'तेज़ बुखार'],
  reduced_milk: ['Less milk', 'दूध कम'],
  udder_swelling: ['Udder swelling', 'थनों में सूजन'],
  milk_clots: ['Clots in milk', 'दूध में छिछड़े'],
  blood_in_milk: ['Blood in milk', 'दूध में खून'],
  diarrhoea: ['Diarrhoea', 'दस्त'],
  bloat: ['Bloat', 'पेट फूलना (अफारा)'],
  cannot_stand: ['Cannot stand', 'उठ नहीं पा रही'],
  breathing_difficulty: ['Breathing difficulty', 'साँस में तकलीफ़'],
  mouth_lesions: ['Mouth blisters', 'मुँह में छाले'],
  foot_lesions: ['Hoof wounds / limping', 'खुर में घाव'],
  skin_nodules: ['Skin lumps', 'चमड़ी पर गाँठें'],
  throat_swelling: ['Throat swelling', 'गले में सूजन'],
  unclear_complaint: ['Health complaint (unclear)', 'तकलीफ़ (साफ़ नहीं)'],
}

export const symptomLabel = (code: string, lang: Lang = currentLang()) =>
  SYMPTOM_LABELS[code] ? pick(SYMPTOM_LABELS[code], lang) : code.replaceAll('_', ' ')

const URGENCY: Record<string, { label: Pair; hint: Pair }> = {
  emergency: { label: ['Emergency', 'इमरजेंसी'], hint: ['Call 1962 / a vet now', 'अभी 1962 / डॉक्टर को बुलाएँ'] },
  vet_24h: { label: ['Vet within 24h', '24 घंटे में डॉक्टर'], hint: ['Show to a vet within 24 hours', '24 घंटे में डॉक्टर को दिखाएँ'] },
  monitor: { label: ['Monitor', 'नज़र रखें'], hint: ['Watch at home', 'घर पर नज़र रखें'] },
}

export function urgencyLabel(level: string, lang: Lang = currentLang()): { label: string; hint: string } {
  const u = URGENCY[level]
  return u ? { label: pick(u.label, lang), hint: pick(u.hint, lang) } : { label: level, hint: '' }
}

const STATUS: Record<string, Pair> = {
  milking: ['Milking', 'दूध दे रही'],
  dry: ['Dry', 'सूखी'],
  heifer: ['Heifer', 'बछिया'],
  calf: ['Calf', 'बछड़ा / बछिया'],
  sold: ['Sold', 'बेच दी'],
  dead: ['Dead', 'मर गई'],
}
export const statusLabel = (code: string, lang: Lang = currentLang()) => (STATUS[code] ? pick(STATUS[code], lang) : code)

const SPECIES: Record<string, Pair> = { cow: ['Cow', 'गाय'], buffalo: ['Buffalo', 'भैंस'] }
export const speciesLabel = (code: string, lang: Lang = currentLang()) => (SPECIES[code] ? pick(SPECIES[code], lang) : code)

const SEX: Record<string, Pair> = { F: ['Female', 'मादा'], M: ['Male', 'नर'] }
export const sexLabel = (code: string, lang: Lang = currentLang()) => (SEX[code] ? pick(SEX[code], lang) : code)

const BREEDING: Record<string, Pair> = {
  open: ['Open (not pregnant)', 'खाली (गाभिन नहीं)'],
  inseminated: ['AI done · check pending', 'AI हो गया · जाँच बाकी'],
  pregnant: ['Pregnant', 'गाभिन'],
  heifer: ['Heifer · waiting for heat', 'बछिया · गर्मी का इंतज़ार'],
  not_applicable: ['Not applicable', 'लागू नहीं'],
}
export const breedingLabel = (code: string, lang: Lang = currentLang()) => (BREEDING[code] ? pick(BREEDING[code], lang) : code)

const BREEDING_NOTES: Record<string, Pair> = {
  watch_return_heat: ['Watch for return heat around the next heat date', 'अगली गर्मी की तारीख के आसपास गर्मी लौटने पर नज़र रखें'],
  first_heat_after_calving_estimate: ['First heat after calving is an estimate', 'ब्याने के बाद पहली गर्मी का अनुमान है'],
  no_heat_history: ['No heat recorded yet', 'अभी तक कोई गर्मी दर्ज नहीं'],
  repeat_breeder_see_vet: ['Repeat breeder: 3+ AIs without conception — see a vet', 'बार-बार AI (3+) पर भी गर्भ नहीं — डॉक्टर को दिखाएँ'],
}
export const breedingNote = (code: string, lang: Lang = currentLang()) => (BREEDING_NOTES[code] ? pick(BREEDING_NOTES[code], lang) : code)

const ROUTES: Record<string, Pair> = {
  supervisor: ['Supervisor', 'मुख्य'],
  confirm: ['Confirmation', 'पुष्टि'],
  triage_followup: ['Triage follow-up', 'जाँच के सवाल'],
  emergency: ['Emergency fast-path', 'इमरजेंसी'],
  medicine: ['Medicine refusal', 'दवा से इनकार'],
}
export const routeLabel = (code: string, lang: Lang = currentLang()) => (ROUTES[code] ? pick(ROUTES[code], lang) : code)

const SESSIONS: Record<string, Pair> = { morning: ['Morning', 'सुबह'], evening: ['Evening', 'शाम'] }
export const sessionLabel = (code: string, lang: Lang = currentLang()) => (SESSIONS[code] ? pick(SESSIONS[code], lang) : code)

/** Name of a feed, vaccine or ration item in the screen language (falls back to English). */
export const localName = (item: { name_en?: string; name_hi?: string | null; name?: string }, lang: Lang = currentLang()) =>
  (lang === 'hi' ? item.name_hi : undefined) || item.name_en || item.name || ''
export const ROUTE_CODES = Object.keys(ROUTES)

/** An animal's name as shown: its Hindi name on Hindi screens when the farmer gave one. */
export const animalName = (a: { name: string; name_hi?: string | null }, lang: Lang = currentLang()) =>
  (lang === 'hi' && a.name_hi) || a.name

const VAX_STATUS: Record<string, Pair> = {
  overdue: ['overdue', 'बाकी'],
  due_soon: ['due soon', 'जल्द'],
  upcoming: ['upcoming', 'आने वाला'],
  done: ['done', 'हो गया'],
  not_applicable: ['not applicable', 'लागू नहीं'],
}
export const vaccineStatusLabel = (code: string, lang: Lang = currentLang()) => (VAX_STATUS[code] ? pick(VAX_STATUS[code], lang) : code.replaceAll('_', ' '))
