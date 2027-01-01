import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  Activity,
  BellRing,
  CalendarCheck,
  CalendarDays,
  LayoutDashboard,
  ListOrdered,
  LogOut,
  Menu,
  ScrollText,
  Stethoscope,
  Upload,
  Users,
  X,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { DateProvider, useDate } from '../context/DateContext'
import { initials, roleLabel } from '../lib/format'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/queue', label: 'Priority queue', icon: ListOrdered },
  { to: '/alerts', label: 'Alerts', icon: BellRing },
  { to: '/equipment', label: 'Equipment', icon: Stethoscope },
  { to: '/schedules', label: 'Maintenance', icon: CalendarCheck },
]
const ADMIN_NAV = [
  { to: '/admin/users', label: 'Users', icon: Users },
  { to: '/admin/audit', label: 'Audit log', icon: ScrollText },
  { to: '/admin/import', label: 'Data import', icon: Upload },
]

function NavItem({ to, label, icon: Icon, end }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors ${
          isActive ? 'bg-brand-600 text-white shadow' : 'text-slate-300 hover:bg-navy-700 hover:text-white'
        }`
      }
    >
      <Icon size={18} />
      <span>{label}</span>
    </NavLink>
  )
}

function NavSection({ title, items }) {
  return (
    <div>
      <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">{title}</p>
      <div className="space-y-1">
        {items.map((item) => (
          <NavItem key={item.to} {...item} />
        ))}
      </div>
    </div>
  )
}

function DateControls() {
  const { info, selected, setSelected, effectiveDate } = useDate()
  const disabled = !info
  const button = (active) =>
    `rounded-lg px-3 py-1.5 text-xs font-medium disabled:opacity-50 ${
      active ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
    }`
  return (
    <div className="flex flex-wrap items-center gap-2">
      <CalendarDays size={16} className="text-slate-400" />
      <input
        type="date"
        aria-label="Snapshot date"
        value={effectiveDate || ''}
        min={info?.first_date}
        max={info?.latest_date}
        disabled={disabled}
        onChange={(e) => {
          const v = e.target.value
          if (v) setSelected(v === info.latest_date ? null : v)
        }}
        className="rounded-lg border border-slate-200 px-2 py-1 text-xs text-slate-700 disabled:opacity-50"
      />
      <button className={button(selected === null)} disabled={disabled} onClick={() => setSelected(null)}>
        Latest
      </button>
      <button
        className={button(Boolean(info) && selected === info.showcase_date)}
        disabled={disabled}
        onClick={() => setSelected(info.showcase_date)}
        title="A day inside the test period where several assets are flagged"
      >
        Showcase
      </button>
    </div>
  )
}

function Shell() {
  const { user, logout, isAdmin } = useAuth()
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()

  useEffect(() => {
    setOpen(false)
  }, [pathname])

  return (
    <div className="flex h-full bg-slate-100">
      {open && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setOpen(false)} aria-hidden="true" />}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-navy-800 text-slate-200 transition-transform duration-200 lg:static lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between px-5">
          <div className="flex items-center gap-2 text-white">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500">
              <Activity size={20} />
            </span>
            <span className="text-lg font-semibold">
              MediPredict<span className="text-brand-100"> AI</span>
            </span>
          </div>
          <button className="text-slate-300 lg:hidden" aria-label="Close menu" onClick={() => setOpen(false)}>
            <X size={20} />
          </button>
        </div>
        <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
          <NavSection title="Monitoring" items={NAV} />
          {isAdmin && <NavSection title="Administration" items={ADMIN_NAV} />}
        </nav>
        <div className="border-t border-white/10 p-4 text-xs text-slate-400">Prototype. All data is simulated.</div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 bg-white px-4 py-3 shadow-sm lg:px-6">
          <div className="flex items-center gap-3">
            <button className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden" aria-label="Open menu" onClick={() => setOpen(true)}>
              <Menu size={20} />
            </button>
            <DateControls />
            <span className="hidden rounded-full bg-brand-50 px-2.5 py-1 text-xs font-medium text-brand-700 sm:inline">
              Simulated snapshot
            </span>
          </div>
          <div className="flex items-center gap-3">
            <div className="hidden text-right sm:block">
              <p className="text-sm font-medium leading-tight text-slate-800">{user?.full_name}</p>
              <p className="text-xs text-slate-500">{roleLabel(user?.role)}</p>
            </div>
            <span className="flex h-9 w-9 items-center justify-center rounded-full bg-navy-700 text-xs font-semibold text-white">
              {initials(user?.full_name)}
            </span>
            <button onClick={logout} aria-label="Sign out" title="Sign out" className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-800">
              <LogOut size={18} />
            </button>
          </div>
        </header>
        <div className="bg-amber-50 px-4 py-1.5 text-center text-xs text-amber-800 lg:px-6">
          SIMULATED data. Risk scores and rankings support, and never replace, staff judgment.
        </div>
        <main className="flex-1 overflow-y-auto p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

export default function Layout() {
  return (
    <DateProvider>
      <Shell />
    </DateProvider>
  )
}
