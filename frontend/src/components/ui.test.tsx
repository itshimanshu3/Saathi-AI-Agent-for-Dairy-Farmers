import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../lib/api'
import { DataTable, ChartFrame } from './charts'
import { EmptyState, ErrorState, UrgencyBadge } from './ui'

describe('status components', () => {
  it('urgency is shown with words, not colour alone', () => {
    const { rerender } = render(<UrgencyBadge level="emergency" showHint />)
    expect(screen.getByText('Emergency')).toBeInTheDocument()
    expect(screen.getByText(/1962/)).toBeInTheDocument()
    rerender(<UrgencyBadge level="vet_24h" />)
    expect(screen.getByText('Vet within 24h')).toBeInTheDocument()
    rerender(<UrgencyBadge level={null} />)
    expect(screen.queryByText(/Vet|Emergency|Monitor/)).toBeNull()
  })

  it('error state shows the API message and retries', async () => {
    const retry = vi.fn()
    render(<ErrorState error={new ApiError(503, 'Server mein dikkat hai.')} onRetry={retry} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Server mein dikkat hai.')
    await userEvent.click(screen.getByRole('button', { name: /retry/i }))
    expect(retry).toHaveBeenCalledOnce()
  })

  it('empty state explains what to do next', () => {
    render(<EmptyState title="Koi pashu nahi" hint="Pehla pashu jodein" />)
    expect(screen.getByText('Koi pashu nahi')).toBeInTheDocument()
    expect(screen.getByText('Pehla pashu jodein')).toBeInTheDocument()
  })
})

describe('ChartFrame', () => {
  it('switches between the chart and a table of the same values', async () => {
    render(
      <ChartFrame
        title="Herd milk"
        series={[{ key: 'litres', name: 'Litres', color: 'var(--series-1)' }]}
        table={<DataTable columns={[{ key: 'date', label: 'Date' }, { key: 'litres', label: 'Litres', align: 'right' }]} rows={[{ date: '8 Dec', litres: '59.4' }]} />}
      >
        <div data-testid="the-chart" />
      </ChartFrame>,
    )
    expect(screen.getByTestId('the-chart')).toBeInTheDocument()
    const toggle = screen.getByRole('button', { name: /table/i })
    expect(toggle).toHaveAttribute('aria-pressed', 'false')
    await userEvent.click(toggle)
    expect(screen.queryByTestId('the-chart')).toBeNull()
    expect(screen.getByRole('columnheader', { name: 'Litres' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '59.4' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /chart/i }))
    expect(screen.getByTestId('the-chart')).toBeInTheDocument()
  })
})
