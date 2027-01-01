export const RISK_COLORS = { Low: '#16a34a', Medium: '#f59e0b', High: '#dc2626' }

// The model was trained on data before this date, so scores earlier than this are optimistic (in-sample).
export const IN_SAMPLE_BEFORE = '2025-10-01'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

export function pct(p, digits = 1) {
  return p == null ? '—' : `${(p * 100).toFixed(digits)}%`
}

export function formatDate(iso) {
  if (!iso) return '—'
  const [y, m, d] = String(iso).slice(0, 10).split('-')
  return `${Number(d)} ${MONTHS[Number(m) - 1]} ${y}`
}

export function initials(name) {
  const parts = (name || '').trim().split(/\s+/).filter(Boolean)
  const first = parts[0]?.[0] || '?'
  const last = parts.length > 1 ? parts[parts.length - 1][0] : ''
  return (first + last).toUpperCase()
}

export function roleLabel(role) {
  if (role === 'administrator') return 'Administrator'
  if (role === 'technician') return 'Technician'
  return role || ''
}
