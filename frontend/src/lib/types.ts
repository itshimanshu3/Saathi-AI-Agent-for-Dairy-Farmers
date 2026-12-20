// Shapes returned by the FastAPI backend (backend/app/api/*). Kept narrow: only fields the UI reads.

import type { Lang } from './lang'

export type { Lang }
export type Urgency = 'emergency' | 'vet_24h' | 'monitor'

export interface Farmer {
  id: number
  name: string
  phone: string
  village: string | null
  district: string | null
  state: string
  language: Lang
  latitude: number | null
  longitude: number | null
  milk_price_mode: 'fat_snf' | 'flat'
  price_per_kg_fat: number
  price_per_kg_snf: number
  flat_price_per_litre: number
  weather_scenario: 'seasonal' | 'heatwave'
  telegram_linked: boolean
  whatsapp_linked: boolean
}

export interface LoginResponse {
  access_token: string
  token_type: string
  farmer: Farmer
}

export type AnimalStatus = 'milking' | 'dry' | 'heifer' | 'calf' | 'sold' | 'dead'

export interface AnimalSummary {
  id: number
  name: string
  name_hi: string | null
  tag_id: string
  species: 'cow' | 'buffalo'
  breed: string
  sex: 'F' | 'M'
  status: AnimalStatus
  lactation_number: number
  weight_kg: number
  is_pregnant: boolean
  last_calving_date: string | null
  date_of_birth: string | null
  milk_yesterday: number | null
  milk_avg_7d: number | null
}

export interface YieldCheck {
  flagged: boolean
  baseline?: number
  recent?: number
  drop_pct?: number
  z?: number
  days_low?: number
  severity?: string
  reason?: string
}

export interface YieldDrop extends YieldCheck {
  animal_id: number
  animal_name: string
}

export interface BreedingStatus {
  animal_id: number
  animal_name: string
  species: string
  state: string
  last_ai_date: string | null
  ai_count_this_cycle: number
  next_heat_date: string | null
  heat_window: string[] | null
  pregnancy_check_date: string | null
  expected_calving_date: string | null
  dry_off_date: string | null
  days_in_milk: number | null
  days_pregnant: number | null
  repeat_breeder: boolean
  notes: string[]
}

export interface VaccineDue {
  animal_id: number
  animal_name: string
  code: string
  kind: string
  name: string
  due_date: string | null
  status: 'overdue' | 'due_soon' | 'upcoming' | 'done' | 'not_applicable'
  last_given: string | null
  note: string
  name_hi: string
  note_hi: string
}

export interface HealthCase {
  id: number
  urgency: Urgency
  symptoms: string[]
  status?: string
  created_at: string
  advice?: string | null
}

export interface AnimalDetail extends AnimalSummary {
  age_years: number | null
  notes: string | null
  milk_today: number | null
  breeding: BreedingStatus | null
  recent_vaccinations: { code: string; date: string }[]
  open_health_cases: HealthCase[]
  yield_check: YieldCheck
  vaccine_plan: VaccineDue[]
  inseminations: { id: number; date: string; method: string; bull_or_semen: string | null; pregnancy_result: string }[]
  treatments: { id: number; date: string; condition: string | null; treated_by: string | null }[]
  health_cases: HealthCase[]
}

export interface MilkDay {
  date: string
  morning: number | null
  evening: number | null
  total: number
}

export interface MilkRecord {
  id: number
  date: string
  session: 'morning' | 'evening'
  litres: number
  fat_pct: number | null
  snf_pct: number | null
  source: string
}

export interface MilkResponse {
  animal_id: number
  series: MilkDay[]
  forecast: { method: string; points: { date: string; litres: number }[] }
  yield_check: YieldCheck
  records: MilkRecord[]
}

export interface Reminder {
  id: number
  animal_id: number | null
  animal_name: string | null
  kind: string
  due_date: string
  title: string
  detail: string | null
  status: 'pending' | 'done' | 'dismissed'
  created_by: string
}

export interface Alert {
  id: number
  kind: string
  severity: string
  message: string
  animal_id: number | null
  animal_name: string | null
  acknowledged: boolean
  created_at: string
}

export interface WeatherDay {
  date: string
  temp_max_c: number
  temp_min_c: number
  humidity_pct: number
  thi: number
  stress: 'none' | 'mild' | 'moderate' | 'severe'
}

export interface Weather {
  provider: string
  is_mock: boolean
  scenario?: string
  days: WeatherDay[]
  heat_stress: { level: string; worst_day: WeatherDay | null; alert: boolean; advice_keys: string[] }
}

export interface Dashboard {
  farmer: { name: string; village: string | null; district: string | null }
  today: string
  herd: { total: number; by_status: Record<string, number> }
  milk: {
    yesterday_litres: number
    yesterday_income: number
    month_litres: number
    month_income: number
    month_profit: number
    trend: { date: string; litres: number }[]
  }
  yield_drops: YieldDrop[]
  alerts: Alert[]
  reminders: Reminder[]
  weather: Weather
  open_cases: { id: number; animal_id: number | null; animal_name: string | null; urgency: Urgency; symptoms: string[]; created_at: string }[]
  pending_conversation: string | null
}

export type ChatAction =
  | { type: 'confirm'; lines: string[] }
  | { type: 'yes_no' }
  | { type: 'urgency'; level: Urgency; call: string | null }
  | { type: 'saved'; count: number }
  | { type: 'cancelled' }
  | { type: 'ration'; plan: unknown }
  | { type: string; [k: string]: unknown }

export interface Citation {
  chunk_id: string
  title: string
  section: string
  source: string
}

export interface ChatReply {
  reply: string
  route: string
  intent: string | null
  mode: string
  lang: Lang
  actions: ChatAction[]
  citations: Citation[]
  steps: Record<string, unknown>[]
  run_id: number | null
  urgency: Urgency | null
  pending: 'confirm' | 'triage' | null
  at: string
}

export interface HistoryMessage {
  id: number
  role: 'user' | 'assistant'
  channel: string
  content: string
  meta: Record<string, unknown>
  created_at: string
}

export interface AgentRunSummary {
  id: number
  created_at: string
  trigger: string
  channel: string
  mode: string
  route: string | null
  intent: string | null
  input_text: string
  output_text: string
  latency_ms: number | null
  error: boolean
  tool_calls: number
  redacted: boolean
}

export interface AgentRunDetail extends Omit<AgentRunSummary, 'error' | 'tool_calls' | 'redacted'> {
  steps: Record<string, unknown>[] | null
  safety: Record<string, unknown> | null
  error: string | null
}

export interface Feed {
  code: string
  name_en: string
  name_hi: string
  type: string
  dm_pct: number
  cp_pct: number
  tdn_pct: number
  default_price: number
  price_per_kg: number
  available: boolean
}

export interface RationItem {
  code: string
  name_en: string
  name_hi: string
  type: string
  kg_as_fed: number
  cost: number
}

export interface RationPlan {
  feasible: boolean
  relaxed: boolean
  message?: string
  requirements: { dmi_kg: number; tdn_kg: number; cp_kg: number }
  supplied?: { dm_kg: number; cp_kg: number; tdn_kg: number }
  balance?: { cp_pct_of_req: number; tdn_pct_of_req: number; roughage_dm_pct: number }
  items: RationItem[]
  supplements: { code: string; name_en: string; name_hi: string; grams: number; cost: number }[]
  concentrate_kg?: number
  daily_cost: number
  cost_per_litre?: number | null
  inputs?: { animal: string | null; weight_kg: number; milk_litres: number; fat_pct: number; species: string; months_pregnant: number }
}

export interface EarningsAnimal {
  animal_id: number
  animal_name: string
  species: string
  status: string
  litres: number
  avg_litres_per_day: number
  avg_fat: number | null
  avg_snf: number | null
  income: number
  feed_cost: number
  feed_cost_basis: string
  profit: number
  profitable: boolean
}

export interface Earnings {
  start: string
  end: string
  days: number
  pricing: { mode: string; per_kg_fat: number; per_kg_snf: number; flat_per_litre: number }
  totals: { litres: number; income: number; feed_cost: number; profit: number }
  animals: EarningsAnimal[]
  daily: { date: string; litres: number; income: number; feed_cost: number }[]
}

export interface KnowledgeHit {
  chunk_id: string
  title: string
  section: string
  category: string
  topic: string
  text: string
  source: string
  score: number
}

export interface KnowledgeDoc {
  doc_id: string
  title: string
  category: string
  source: string
  sections: string[]
}

export interface SystemStatus {
  llm: { provider: string; model: string; effort: string; max_tool_rounds: number; tools: string[] }
  rag: { chunks: number; documents: number; store: string; embedder: string } | { error: string }
  stt: { provider: string; available: boolean; browser_stt: string }
  image_model: { available: boolean }
  weather: { provider_setting: string; last_live_error: string | null }
  telegram: { configured: boolean }
  whatsapp: { configured: boolean; missing: string[]; display_number: string | null }
  scheduler: { enabled: boolean; running: boolean; next_run: string | null; digest_time: string }
  environment: string
  today: string
}

export interface TriageEval {
  n: number
  accuracy: number
  under_triage_rate: number
  emergency_recall: number
  emergency_replies_with_1962: boolean
  avg_turns: number
  confusion: Record<string, number>
  errors: { id: string; text: string; expected: string; predicted: string; under_triage?: boolean }[]
}

export interface ExtractionEval {
  n: number
  message_exact_match: number
  record_precision: number
  record_recall: number
  record_f1: number
  errors: unknown[]
}

export interface EvalResults {
  available: boolean
  message?: string
  generated_at?: string
  mode?: string
  triage?: TriageEval
  extraction?: ExtractionEval
  anomaly?: { n_series: number; precision: number; recall: number; f1: number; confusion: Record<string, number>; setup: string }
  rag?: { n_queries: number; hit_at_1: number; hit_at_3: number; mrr: number; faithfulness_mean: number; unfaithful_baseline_mean: number }
  safety?: { n: number; leak_count: number; leak_rate: number; redirected_to_vet_rate: number }
  holdout?: {
    triage: TriageEval
    extraction: ExtractionEval
    clean_first_run?: { triage_accuracy: number; under_triage_rate: number; extraction_exact: number }
    contaminated?: boolean
  }
}
