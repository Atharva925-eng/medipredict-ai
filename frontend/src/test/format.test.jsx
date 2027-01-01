import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { RiskBadge } from '../components/ui'
import { formatDate, initials, pct, roleLabel } from '../lib/format'

describe('format helpers', () => {
  it('formats percentages and missing values', () => {
    expect(pct(0.25)).toBe('25.0%')
    expect(pct(0.25, 0)).toBe('25%')
    expect(pct(null)).toBe('—')
  })

  it('formats ISO dates without timezone shifts', () => {
    expect(formatDate('2026-07-10')).toBe('10 Jul 2026')
    expect(formatDate(null)).toBe('—')
  })

  it('builds initials and role labels', () => {
    expect(initials('Test Administrator')).toBe('TA')
    expect(initials('')).toBe('?')
    expect(roleLabel('administrator')).toBe('Administrator')
    expect(roleLabel('technician')).toBe('Technician')
  })
})

describe('RiskBadge', () => {
  it('shows the level', () => {
    render(<RiskBadge level="High" />)
    expect(screen.getByText('High')).toBeInTheDocument()
  })

  it('shows "Not scored" when there is no level', () => {
    render(<RiskBadge level={null} />)
    expect(screen.getByText('Not scored')).toBeInTheDocument()
  })
})
