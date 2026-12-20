import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { tokenStore } from '../lib/api'
import { jsonResponse, mockFetch, renderApp } from '../test/utils'
import LoginPage from './LoginPage'

const FARMER = { id: 1, name: 'Ramesh Yadav', phone: '9000000001', village: 'Chicholi', district: 'Betul', language: 'en' }

afterEach(() => vi.unstubAllGlobals())

function loginScreen() {
  return renderApp(
    <Routes>
      <Route path="/login" element={<LoginPage mode="login" />} />
      <Route path="/" element={<div>home page</div>} />
    </Routes>,
    { route: '/login' },
  )
}

describe('login', () => {
  it('checks the phone number before calling the server', async () => {
    const f = mockFetch(() => jsonResponse(500, null))
    loginScreen()
    await userEvent.type(screen.getByLabelText('Mobile number'), '12345')
    await userEvent.click(screen.getByRole('button', { name: /^log in$/i }))
    expect(await screen.findByText(/10-digit mobile number/)).toBeInTheDocument()
    expect(screen.getByLabelText('Mobile number')).toHaveAttribute('aria-invalid', 'true')
    expect(f).not.toHaveBeenCalled()
  })

  it('keeps only digits in the phone field', async () => {
    mockFetch(() => jsonResponse(500, null))
    loginScreen()
    await userEvent.type(screen.getByLabelText('Mobile number'), '90-00 00a0001')
    expect(screen.getByLabelText('Mobile number')).toHaveValue('9000000001')
  })

  it('shows the server message for a wrong password and stays on the page', async () => {
    mockFetch(() => jsonResponse(401, { detail: 'Wrong phone number or password' }))
    loginScreen()
    await userEvent.type(screen.getByLabelText('Mobile number'), '9000000001')
    await userEvent.type(screen.getByLabelText('Password'), 'nope')
    await userEvent.click(screen.getByRole('button', { name: /^log in$/i }))
    expect(await screen.findByText('Wrong phone number or password')).toBeInTheDocument()
    expect(tokenStore.get()).toBeNull()
  })

  it('stores the token and goes to the dashboard on success', async () => {
    const f = mockFetch(() => jsonResponse(200, { access_token: 'tok-ok', farmer: FARMER }))
    loginScreen()
    await userEvent.type(screen.getByLabelText('Mobile number'), '9000000001')
    await userEvent.type(screen.getByLabelText('Password'), 'demo-pass-123')
    await userEvent.click(screen.getByRole('button', { name: /^log in$/i }))
    expect(await screen.findByText('home page')).toBeInTheDocument()
    expect(tokenStore.get()).toBe('tok-ok')
    expect(JSON.parse(String(f.mock.calls[0][1]?.body))).toEqual({ phone: '9000000001', password: 'demo-pass-123' })
  })
})

describe('language', () => {
  it('the login page can switch to Hindi, and only Hindi is shown', async () => {
    mockFetch(() => jsonResponse(500, null))
    loginScreen()
    expect(screen.getByRole('button', { name: 'English' })).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(screen.getByRole('button', { name: 'हिंदी' }))
    expect(screen.getByLabelText('मोबाइल नंबर')).toBeInTheDocument()
    expect(screen.queryByLabelText('Mobile number')).toBeNull()
    expect(screen.getByRole('button', { name: 'लॉगिन' })).toBeInTheDocument()
    expect(localStorage.getItem('saathi.lang')).toBe('hi')
  })

  it('a new account is registered with the chosen language', async () => {
    const f = mockFetch(() => jsonResponse(200, { access_token: 'tok-new', farmer: { ...FARMER, language: 'hi' } }))
    renderApp(
      <Routes>
        <Route path="/register" element={<LoginPage mode="register" />} />
        <Route path="/" element={<div>home page</div>} />
      </Routes>,
      { route: '/register' },
    )
    await userEvent.selectOptions(screen.getByLabelText('Language'), 'hi')
    await userEvent.type(screen.getByLabelText('नाम'), 'Sunita Bai')
    await userEvent.type(screen.getByLabelText('मोबाइल नंबर'), '9000000002')
    await userEvent.type(screen.getByLabelText('पासवर्ड'), 'long-enough-pass')
    await userEvent.click(screen.getByRole('button', { name: 'खाता बनाएँ' }))
    expect(await screen.findByText('home page')).toBeInTheDocument()
    expect(JSON.parse(String(f.mock.calls[0][1]?.body))).toMatchObject({ name: 'Sunita Bai', language: 'hi' })
  })
})

describe('route guard', () => {
  it('sends a signed-out visitor from a private page to the login form', async () => {
    const f = mockFetch(() => jsonResponse(500, null))
    renderApp(<App />, { route: '/herd' })
    expect(await screen.findByLabelText('Mobile number')).toBeInTheDocument()
    expect(f).not.toHaveBeenCalled()
  })

  it('drops an expired token and asks for login again', async () => {
    tokenStore.set('expired')
    mockFetch(() => jsonResponse(401, { detail: 'Token expired' }))
    renderApp(<App />, { route: '/' })
    expect(await screen.findByLabelText('Mobile number')).toBeInTheDocument()
    await waitFor(() => expect(tokenStore.get()).toBeNull())
  })
})
