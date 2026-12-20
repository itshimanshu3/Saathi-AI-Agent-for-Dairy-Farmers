// The farmer's language for screens and replies: English or Hindi. Anything that is not Hindi (for example
// the old 'hinglish' setting) means English. Signed in, the farmer's saved setting decides; on the login page
// the last language used on this device does.

export type Lang = 'en' | 'hi'

export const LANG_OPTIONS: { value: Lang; label: string }[] = [
  { value: 'en', label: 'English' },
  { value: 'hi', label: 'हिंदी' },
]

export const normLang = (v: unknown): Lang => (v === 'hi' ? 'hi' : 'en')

const KEY = 'saathi.lang'

export const langStore = {
  get(): Lang {
    try {
      return normLang(localStorage.getItem(KEY))
    } catch {
      return 'en'
    }
  },
  set(lang: Lang) {
    try {
      localStorage.setItem(KEY, lang)
    } catch {
      /* storage may be blocked (private mode); the default is fine */
    }
  },
}

let current: Lang = 'en'

/** Language used by plain helpers outside React (dates, labels); kept in step by AuthProvider. */
export const currentLang = (): Lang => current

export function setCurrentLang(lang: Lang) {
  current = lang
  if (typeof document !== 'undefined') {
    document.documentElement.lang = lang
    document.title = lang === 'hi' ? 'साथी · डेयरी सहायक' : 'Saathi · Dairy helper'
  }
}

/** Pick the English or Hindi text. */
export const tr = (lang: Lang, en: string, hi: string) => (lang === 'hi' ? hi : en)

/** Pick from a bilingual [English, Hindi] pair. */
export const pick = (pair: readonly [string, string], lang: Lang = current) => pair[lang === 'hi' ? 1 : 0]

/** Locale for dates and numbers (numbers stay in 0-9 digits in both). */
export const localeOf = (lang: Lang = current) => (lang === 'hi' ? 'hi-IN' : 'en-IN')

/** Browser speech (voice typing and read-aloud) language. */
export const speechLangOf = (lang: Lang) => (lang === 'hi' ? 'hi-IN' : 'en-IN')
