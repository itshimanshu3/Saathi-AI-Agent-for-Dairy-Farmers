import { describe, expect, it } from 'vitest'
import { animalName, daysBetween, fmtDate, fmtDateTime, fmtLitres, fmtNum, fmtPct, fmtRupees, localName, relativeDay, statusLabel, symptomLabel } from './format'
import { setCurrentLang } from './lang'

describe('number formatting', () => {
  it('formats rupees and litres in the Indian style', () => {
    expect(fmtRupees(21666)).toMatch(/₹\s?21,666/)
    expect(fmtRupees(1234567)).toMatch(/12,34,567/)
    expect(fmtLitres(7.45)).toBe('7.5 L')
  })

  it('shows a dash for missing values instead of NaN or 0', () => {
    for (const f of [fmtRupees, fmtLitres, (v: number | null) => fmtNum(v), (v: number | null) => fmtPct(v)]) {
      expect(f(null)).toBe('—')
      expect(f(Number.NaN)).toBe('—')
    }
  })
})

describe('dates', () => {
  it('formats a calendar date without shifting it by the browser timezone', () => {
    expect(fmtDate('2026-12-09')).toMatch(/^9 Dec$/)
    expect(fmtDate('2026-12-09', { withYear: true })).toMatch(/9 Dec 2026/)
    expect(fmtDate(null)).toBe('—')
  })

  it('shows timestamps in India time (UTC 20:50 is 02:20 next day in IST)', () => {
    const out = fmtDateTime('2026-12-08T20:50:10+00:00')
    expect(out).toMatch(/9 Dec/)
    expect(out).toMatch(/02:20/i)
  })

  it('counts days and describes them relative to today', () => {
    expect(daysBetween('2026-11-30', '2026-12-02')).toBe(2)
    expect(daysBetween('2026-12-02', '2026-11-30')).toBe(-2)
    expect(relativeDay('2026-12-09', '2026-12-09')).toBe('today')
    expect(relativeDay('2026-12-10', '2026-12-09')).toBe('tomorrow')
    expect(relativeDay('2026-12-08', '2026-12-09')).toBe('yesterday')
    expect(relativeDay('2026-12-14', '2026-12-09')).toBe('in 5 days')
    expect(relativeDay('2026-12-06', '2026-12-09')).toBe('3 days ago')
    expect(relativeDay('2026-12-09', '2026-12-09', 'hi')).toBe('आज')
    expect(relativeDay('2026-12-14', '2026-12-09', 'hi')).toBe('5 दिन में')
  })

  it('labels unknown symptom codes readably', () => {
    expect(symptomLabel('some_new_code')).toBe('some new code')
  })
})

describe('screen language', () => {
  it('labels follow the language: English or Hindi, never both', () => {
    expect(symptomLabel('fever')).toBe('Fever')
    expect(statusLabel('milking')).toBe('Milking')
    setCurrentLang('hi')
    expect(symptomLabel('fever')).toBe('बुखार')
    expect(statusLabel('milking')).toBe('दूध दे रही')
    expect(fmtDate('2026-12-09')).toMatch(/^9 दिस/)
  })

  it('uses Hindi names on Hindi screens when there is one', () => {
    const feed = { name_en: 'Mustard cake', name_hi: 'सरसों की खल' }
    expect(localName(feed)).toBe('Mustard cake')
    expect(animalName({ name: 'Gauri', name_hi: 'गौरी' })).toBe('Gauri')
    setCurrentLang('hi')
    expect(localName(feed)).toBe('सरसों की खल')
    expect(animalName({ name: 'Gauri', name_hi: 'गौरी' })).toBe('गौरी')
    expect(animalName({ name: 'Bhuri', name_hi: null })).toBe('Bhuri')
  })
})
