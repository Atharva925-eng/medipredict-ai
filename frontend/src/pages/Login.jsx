import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { Activity, Check, Loader2 } from 'lucide-react'
import { errorMessage } from '../api/client'
import { useAuth } from '../context/AuthContext'

const POINTS = [
  'Explainable risk alerts in plain language',
  'A ranked maintenance priority queue',
  'Risk history, trends and inspection scheduling',
]

export default function Login() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to="/" replace />

  async function onSubmit(e) {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await login(username.trim(), password)
      navigate('/', { replace: true })
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid min-h-full lg:grid-cols-2">
      <div className="hidden flex-col justify-between bg-gradient-to-br from-navy-900 via-navy-700 to-brand-500 p-12 text-white lg:flex">
        <div className="flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-white/15">
            <Activity size={24} />
          </span>
          <span className="text-2xl font-semibold">MediPredict AI</span>
        </div>
        <div>
          <h1 className="text-4xl font-semibold leading-tight">Predictive maintenance for hospital equipment</h1>
          <ul className="mt-8 space-y-3">
            {POINTS.map((p) => (
              <li key={p} className="flex items-center gap-3 text-white/90">
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-white/20">
                  <Check size={14} />
                </span>
                {p}
              </li>
            ))}
          </ul>
        </div>
        <p className="text-sm text-white/70">Final-year prototype. All data is simulated.</p>
      </div>

      <div className="flex items-center justify-center p-6">
        <form onSubmit={onSubmit} className="card w-full max-w-sm p-8" noValidate>
          <h2 className="text-2xl font-semibold text-slate-800">Sign in</h2>
          <p className="mt-1 text-sm text-slate-500">Use the account created for you by an administrator.</p>

          <label htmlFor="username" className="mt-6 block text-sm font-medium text-slate-700">
            Username
          </label>
          <input
            id="username"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
          />

          <label htmlFor="password" className="mt-4 block text-sm font-medium text-slate-700">
            Password
          </label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
          />

          {error && (
            <div role="alert" className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={busy || !username.trim() || !password}
            className="mt-6 flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 py-2.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-60"
          >
            {busy && <Loader2 className="animate-spin" size={16} />}
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      </div>
    </div>
  )
}
