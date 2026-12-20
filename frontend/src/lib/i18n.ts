import { useCallback } from 'react'
import { useAuth } from './auth'
import { tr, type Lang } from './lang'

/** The language the screens are shown in (the farmer's setting, or the login page's choice). */
export function useLang(): Lang {
  return useAuth().lang
}

/** `t('Milk', 'दूध')` returns the text for the current language. Using it also re-renders on a language change. */
export function useT(): (en: string, hi: string) => string {
  const lang = useLang()
  return useCallback((en: string, hi: string) => tr(lang, en, hi), [lang])
}
