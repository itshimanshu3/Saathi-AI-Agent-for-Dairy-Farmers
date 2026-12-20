// Browser speech: Web Speech API recognition and speechSynthesis, in English (en-IN) or Hindi (hi-IN) to match
// the screen language. Both are optional; the UI degrades to typing when the browser lacks them (e.g. Firefox
// has no SpeechRecognition).
import { useCallback, useEffect, useRef, useState } from 'react'
import { currentLang, speechLangOf, tr, type Lang } from './lang'

interface RecognitionResultEvent {
  resultIndex: number
  results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }>
}

interface Recognition {
  lang: string
  interimResults: boolean
  continuous: boolean
  maxAlternatives: number
  start(): void
  stop(): void
  abort(): void
  onresult: ((e: RecognitionResultEvent) => void) | null
  onerror: ((e: { error: string }) => void) | null
  onend: (() => void) | null
}

type RecognitionCtor = new () => Recognition

function recognitionCtor(): RecognitionCtor | null {
  if (typeof window === 'undefined') return null
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

export const speechInputSupported = () => recognitionCtor() !== null
export const speechOutputSupported = () => typeof window !== 'undefined' && 'speechSynthesis' in window

const MIC_ERRORS: Record<string, [string, string]> = {
  'not-allowed': ['Microphone permission was not given. Allow the mic in the browser settings.', 'माइक की अनुमति नहीं मिली। ब्राउज़र सेटिंग्स में माइक की अनुमति दें।'],
  'no-speech': ['Nothing was heard. Please speak again.', 'कुछ सुनाई नहीं दिया। दोबारा बोलें।'],
  'audio-capture': ['No microphone found.', 'माइक नहीं मिला।'],
  network: ['Voice typing needs the internet.', 'आवाज़ पहचानने के लिए इंटरनेट चाहिए।'],
}

/** Voice typing in the given language (English or Hindi). */
export function useSpeechInput(onFinal: (text: string) => void, lang: Lang = currentLang()) {
  const [listening, setListening] = useState(false)
  const [interim, setInterim] = useState('')
  const [error, setError] = useState<string | null>(null)
  const recRef = useRef<Recognition | null>(null)
  const finalRef = useRef(onFinal)
  useEffect(() => {
    finalRef.current = onFinal
  }, [onFinal])

  useEffect(() => () => recRef.current?.abort(), [])

  const start = useCallback(() => {
    const Ctor = recognitionCtor()
    if (!Ctor) {
      setError(tr(lang, 'Voice typing is not available in this browser (try Chrome on Android).', 'इस ब्राउज़र में आवाज़ से लिखना उपलब्ध नहीं है (Android पर Chrome आज़माएँ)।'))
      return
    }
    setError(null)
    setInterim('')
    const rec = new Ctor()
    rec.lang = speechLangOf(lang)
    rec.interimResults = true
    rec.continuous = false
    rec.maxAlternatives = 1
    rec.onresult = (e) => {
      let text = ''
      let final = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i]
        if (r.isFinal) final += r[0].transcript
        else text += r[0].transcript
      }
      setInterim(text)
      if (final.trim()) finalRef.current(final.trim())
    }
    rec.onerror = (e) => setError(MIC_ERRORS[e.error] ? tr(lang, ...MIC_ERRORS[e.error]) : tr(lang, `Mic error: ${e.error}`, `माइक में दिक्कत: ${e.error}`))
    rec.onend = () => {
      setListening(false)
      setInterim('')
    }
    recRef.current = rec
    rec.start()
    setListening(true)
  }, [lang])

  const stop = useCallback(() => recRef.current?.stop(), [])
  return { listening, interim, error, start, stop, supported: speechInputSupported() }
}

/** The language a text is written in: Hindi if it is mostly Devanagari letters, else English. */
export function textLang(text: string): Lang {
  const dev = (text.match(/[\u0900-\u097F]/g) ?? []).length
  const lat = (text.match(/[A-Za-z]/g) ?? []).length
  return dev > lat ? 'hi' : 'en'
}

/** Read a reply aloud in the language it is written in. Strips bullets and arrow/dash punctuation noise. */
export function speak(text: string) {
  if (!speechOutputSupported()) return false
  const synth = window.speechSynthesis
  synth.cancel()
  const lang = textLang(text)
  const u = new SpeechSynthesisUtterance(text.replace(/[•→—]/g, ' ').replace(/\s+/g, ' ').trim())
  u.lang = speechLangOf(lang)
  u.rate = 0.95
  const voice = synth.getVoices().find((v) => v.lang?.toLowerCase().replace('_', '-') === u.lang.toLowerCase())
    ?? synth.getVoices().find((v) => v.lang?.toLowerCase().startsWith(lang))
  if (voice) u.voice = voice
  synth.speak(u)
  return true
}

export function stopSpeaking() {
  if (speechOutputSupported()) window.speechSynthesis.cancel()
}
