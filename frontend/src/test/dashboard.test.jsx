import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { DateContext } from '../context/DateContext'
import Dashboard from '../pages/Dashboard'

vi.mock('../api/client', () => ({
  api: { get: vi.fn() },
  errorMessage: (e) => e.message,
}))

// Deliberately unusual numbers: the page must show exactly what the API returns.
const DASH = {
  as_of_date: '2026-07-10',
  alert_threshold: 0.15,
  total_assets: 11,
  scored_assets: 11,
  levels: { Low: 4, Medium: 6, High: 1 },
  flagged_assets: 7,
  service_overdue_assets: 5,
  expected_failures_next_30d: 3.4,
  expected_failures_note: 'Note from the server',
  average_risk_by_area: [{ area: 'Area Alpha', average_risk: 0.2, assets: 3 }],
  schedules: { Scheduled: 2, Completed: 1, Deferred: 0, scheduled_but_past_due: 1 },
}

const QUEUE = {
  unscored_assets: ['QQ-09'],
  items: [
    {
      rank: 1, asset_code: 'ZZ-01', asset_name: 'Zeta Unit', area: 'Area Alpha', criticality: 3,
      criticality_label: 'High', risk_probability: 0.31, risk_level: 'High', flagged: true,
      priority_score: 0.62, explanation: 'High risk (31%): test sentence one.', top_check: 'Check the zeta part',
    },
    {
      rank: 2, asset_code: 'YY-02', asset_name: 'Yankee Unit', area: 'Area Beta', criticality: 2,
      criticality_label: 'Medium', risk_probability: 0.05, risk_level: 'Low', flagged: false,
      priority_score: 0.08, explanation: 'Low risk (5%): nothing stands out.', top_check: null,
    },
  ],
}

function renderDashboard() {
  const date = { info: null, error: null, selected: null, setSelected: vi.fn(), params: {}, effectiveDate: '2026-07-10' }
  return render(
    <DateContext.Provider value={date}>
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>
    </DateContext.Provider>,
  )
}

describe('Dashboard', () => {
  beforeEach(() => {
    api.get.mockReset()
  })

  it('shows the values returned by the API, not built-in numbers', async () => {
    api.get.mockImplementation((url) => Promise.resolve({ data: url === '/dashboard' ? DASH : QUEUE }))
    renderDashboard()
    expect(await screen.findByTestId('flagged-count')).toHaveTextContent('7')
    expect(screen.getByTestId('overdue-count')).toHaveTextContent('5')
    expect(screen.getByTestId('expected-failures')).toHaveTextContent('3.4')
    expect(screen.getByText('Note from the server')).toBeInTheDocument()
    expect(screen.getAllByText('Zeta Unit').length).toBeGreaterThan(0)
    expect(screen.getByText(/test sentence one/)).toBeInTheDocument()
    expect(screen.getByText(/QQ-09/)).toBeInTheDocument()
    expect(screen.queryByRole('note')).not.toBeInTheDocument() // 2026 is after the in-sample period
  })

  it('warns when the chosen date is inside the training period', async () => {
    api.get.mockImplementation((url) =>
      Promise.resolve({ data: url === '/dashboard' ? { ...DASH, as_of_date: '2025-03-01' } : QUEUE }),
    )
    renderDashboard()
    expect(await screen.findByRole('note')).toHaveTextContent(/in-sample/)
  })

  it('shows an error message when the server cannot be reached', async () => {
    api.get.mockRejectedValue(new Error('boom'))
    renderDashboard()
    expect(await screen.findByRole('alert')).toHaveTextContent('boom')
  })
})
