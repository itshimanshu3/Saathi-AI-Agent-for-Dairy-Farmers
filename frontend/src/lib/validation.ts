import { currentLang, tr } from './lang'

const t = (en: string, hi: string) => tr(currentLang(), en, hi)

export const PHONE_RX = /^[6-9]\d{9}$/
export const TAG_RX = /^\d{12}$/

export function validateLogin(phone: string, password: string, mode: 'login' | 'register', name = ''): Record<string, string> {
  const errs: Record<string, string> = {}
  if (!PHONE_RX.test(phone)) errs.phone = t('Enter a 10-digit mobile number (starting with 6, 7, 8 or 9).', '10 अंकों का मोबाइल नंबर लिखें (6, 7, 8 या 9 से शुरू)।')
  if (mode === 'register') {
    if (password.length < 8) errs.password = t('Password must be at least 8 characters.', 'पासवर्ड कम से कम 8 अक्षर का हो।')
    if (name.trim().length < 2) errs.name = t('Enter your name.', 'अपना नाम लिखें।')
  } else if (!password) {
    errs.password = t('Enter your password.', 'पासवर्ड लिखें।')
  }
  return errs
}

export interface AnimalForm {
  name: string
  tag_id: string
  species: 'cow' | 'buffalo'
  breed: string
  status: string
  lactation_number: string
  weight_kg: string
  date_of_birth: string
  last_calving_date: string
}

/** Client-side checks mirror the API's (backend/app/api/schemas.py); the server re-validates everything. */
export function validateAnimal(f: AnimalForm, today: string): Record<string, string> {
  const errs: Record<string, string> = {}
  if (!f.name.trim()) errs.name = t('Enter a name.', 'नाम लिखें।')
  if (!TAG_RX.test(f.tag_id)) errs.tag_id = t('Bharat Pashudhan ear-tag: exactly 12 digits.', 'भारत पशुधन ईयर-टैग: पूरे 12 अंक।')
  const w = Number(f.weight_kg)
  if (!Number.isFinite(w) || w < 20 || w > 1200) errs.weight_kg = t('Weight 20–1200 kg.', 'वज़न 20–1200 किलो।')
  const lac = Number(f.lactation_number)
  if (!Number.isInteger(lac) || lac < 0 || lac > 15) errs.lactation_number = '0–15.'
  for (const k of ['date_of_birth', 'last_calving_date'] as const) {
    if (f[k] && f[k] > today) errs[k] = t('The date cannot be in the future.', 'आगे की तारीख नहीं हो सकती।')
  }
  return errs
}

export function validateMilk(litres: string, date: string, today: string): Record<string, string> {
  const errs: Record<string, string> = {}
  const v = Number(litres)
  if (litres.trim() === '' || !Number.isFinite(v) || v < 0 || v > 60) errs.litres = t('0–60 litres.', '0–60 लीटर।')
  if (!date) errs.date = t('Choose a date.', 'तारीख चुनें।')
  else if (date > today) errs.date = t('The date cannot be in the future.', 'आगे की तारीख नहीं हो सकती।')
  return errs
}
