import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { setCurrentLang } from '../lib/lang'
import { Bubble, type ChatItem } from './ChatPage'

const reply = (over: Partial<ChatItem>): ChatItem => ({ key: 'k', role: 'assistant', text: 'Gauri — today (morning): 6.0 L. Shall I save this?', ...over })

function show(m: ChatItem, { isLast = true, busy = false } = {}) {
  const onQuick = vi.fn()
  render(
    <MemoryRouter>
      <Bubble m={m} isLast={isLast} busy={busy} onQuick={onQuick} />
    </MemoryRouter>,
  )
  return onQuick
}

describe('chat bubble', () => {
  it('a "Shall I save this?" confirmation offers Yes / No buttons that answer it', async () => {
    const onQuick = show(reply({ actions: [{ type: 'confirm', lines: [] }] }))
    await userEvent.click(screen.getByRole('button', { name: 'Yes' }))
    expect(onQuick).toHaveBeenCalledWith('yes')
    await userEvent.click(screen.getByRole('button', { name: 'No' }))
    expect(onQuick).toHaveBeenLastCalledWith('no')
    expect(screen.queryByRole('button', { name: "Don't know" })).toBeNull()
  })

  it('a triage question also offers "Don\'t know"', async () => {
    const onQuick = show(reply({ text: 'Does the animal have a fever?', actions: [{ type: 'yes_no' }] }))
    await userEvent.click(screen.getByRole('button', { name: "Don't know" }))
    expect(onQuick).toHaveBeenCalledWith('not sure')
  })

  it('on Hindi screens the buttons and answers are in Hindi', async () => {
    setCurrentLang('hi')
    const onQuick = show(reply({ text: 'क्या उसे बुखार है?', actions: [{ type: 'yes_no' }] }))
    await userEvent.click(screen.getByRole('button', { name: 'हाँ' }))
    expect(onQuick).toHaveBeenCalledWith('हाँ')
    await userEvent.click(screen.getByRole('button', { name: 'पता नहीं' }))
    expect(onQuick).toHaveBeenLastCalledWith('पता नहीं')
    expect(screen.queryByRole('button', { name: 'Yes' })).toBeNull()
  })

  it('old questions further up the conversation have no buttons', () => {
    show(reply({ actions: [{ type: 'confirm', lines: [] }] }), { isLast: false })
    expect(screen.queryByRole('button', { name: 'Yes' })).toBeNull()
  })

  it('buttons are disabled while a reply is in flight', () => {
    show(reply({ actions: [{ type: 'confirm', lines: [] }] }), { busy: true })
    expect(screen.getByRole('button', { name: 'Yes' })).toBeDisabled()
  })

  it('an emergency shows the urgency in words and a tap-to-call 1962 button', () => {
    show(reply({ text: 'Kali: call 1962 now.', actions: [{ type: 'urgency', level: 'emergency', call: '1962' }] }))
    expect(screen.getByText('Emergency')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Call 1962/ })).toHaveAttribute('href', 'tel:1962')
  })

  it('a monitor result shows no call button', () => {
    show(reply({ text: 'Watch at home.', actions: [{ type: 'urgency', level: 'monitor', call: null }] }))
    expect(screen.getByText('Monitor')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /1962/ })).toBeNull()
  })

  it('knowledge answers link each source to the knowledge page', () => {
    show(reply({ text: 'Preventing mastitis…', citations: [{ chunk_id: 'c1', title: 'Mastitis', section: 'Prevention', source: 'kb/mastitis.md' }] }))
    expect(screen.getByText('Source:')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Mastitis › Prevention/ })).toHaveAttribute('href', '/knowledge?q=Mastitis')
  })

  it('shows the saved-record confirmation and the route details on demand', async () => {
    show(reply({ text: 'Saved', actions: [{ type: 'saved', count: 1 }], route: 'confirm', intent: 'log_milk', mode: 'offline', runId: 7 }))
    expect(screen.getByText(/1 record saved/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Details/ }))
    expect(screen.getByRole('link', { name: 'run #7' })).toHaveAttribute('href', '/agent?run=7')
  })

  it('user messages render as plain text (no HTML injection)', () => {
    render(<Bubble m={{ key: 'u', role: 'user', text: '<img src=x onerror=alert(1)>' }} isLast={false} busy={false} onQuick={() => {}} />)
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })
})
