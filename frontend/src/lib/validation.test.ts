import { describe, expect, it } from 'vitest'
import { type AnimalForm, validateAnimal, validateLogin, validateMilk } from './validation'

const animal = (over: Partial<AnimalForm> = {}): AnimalForm => ({
  name: 'Sundari',
  tag_id: '998877665544',
  species: 'cow',
  breed: 'Sahiwal',
  status: 'milking',
  lactation_number: '2',
  weight_kg: '380',
  date_of_birth: '2021-03-01',
  last_calving_date: '2026-10-01',
  ...over,
})

describe('validateLogin', () => {
  it('accepts an Indian mobile number and a password', () => {
    expect(validateLogin('9000000001', 'x', 'login')).toEqual({})
  })
  it.each(['12345', '5000000001', '90000000011', '90000abc01'])('rejects phone %s', (phone) => {
    expect(validateLogin(phone, 'secret', 'login')).toHaveProperty('phone')
  })
  it('needs a name and an 8+ character password to register', () => {
    const errs = validateLogin('9000000001', 'short', 'register', ' ')
    expect(Object.keys(errs).sort()).toEqual(['name', 'password'])
    expect(validateLogin('9000000001', 'long-enough', 'register', 'Ramesh')).toEqual({})
  })
})

describe('validateAnimal', () => {
  const today = '2026-12-09'
  it('accepts a complete animal', () => {
    expect(validateAnimal(animal(), today)).toEqual({})
  })
  it('requires a 12-digit Bharat Pashudhan tag', () => {
    expect(validateAnimal(animal({ tag_id: '12345678901' }), today)).toHaveProperty('tag_id')
    expect(validateAnimal(animal({ tag_id: '12345678901a' }), today)).toHaveProperty('tag_id')
  })
  it('rejects impossible weights, lactations and future dates', () => {
    const errs = validateAnimal(animal({ weight_kg: '5', lactation_number: '1.5', last_calving_date: '2026-12-10', name: '' }), today)
    expect(Object.keys(errs).sort()).toEqual(['lactation_number', 'last_calving_date', 'name', 'weight_kg'])
  })
})

describe('validateMilk', () => {
  it('accepts 0–60 litres up to today', () => {
    expect(validateMilk('7.5', '2026-12-09', '2026-12-09')).toEqual({})
    expect(validateMilk('0', '2026-12-01', '2026-12-09')).toEqual({})
  })
  it('rejects blank, negative, too large and future entries', () => {
    expect(validateMilk('', '2026-12-09', '2026-12-09')).toHaveProperty('litres')
    expect(validateMilk('-1', '2026-12-09', '2026-12-09')).toHaveProperty('litres')
    expect(validateMilk('61', '2026-12-09', '2026-12-09')).toHaveProperty('litres')
    expect(validateMilk('5', '2026-12-10', '2026-12-09')).toHaveProperty('date')
  })
})
