import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, Cell, Pie, PieChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CalendarCheck, ShieldAlert, Wrench, Wrench as WrenchIcon } from 'lucide-react'
import { api, errorMessage } from '../api/client'
import { useDate } from '../context/DateContext'
import { Card, CardTitle, ErrorBox, RiskBadge, Ring, Spinner, StatCard } from '../components/ui'
import { IN_SAMPLE_BEFORE, RISK_COLORS, formatDate, pct } from '../lib/format'

const LEVELS = ['Low', 'Medium', 'High']

export default function Dashboard() {
  const { params, selected } = useDate()
  const [state, setState] = useState({ loading: true, error: null, dash: null, queue: null })
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let cancelled = false
    setState((s) => ({ ...s, loading: true, error: null }))
    Promise.all([api.get('/dashboard', { params }), api.get('/queue', { params })])
      .then(([d, q]) => {
        if (!cancelled) setState({ loading: false, error: null, dash: d.data, queue: q.data })
      })
      .catch((e) => {
        if (!cancelled) setState({ loading: false, error: errorMessage(e), dash: null, queue: null })
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, tick])

  if (state.loading) return <Spinner label="Loading the dashboard. Scoring a date for the first time can take a few seconds." />
  if (state.error) return <ErrorBox message={state.error} onRetry={() => setTick((t) => t + 1)} />

  const { dash, queue } = state
  const flaggedShare = dash.scored_assets ? dash.flagged_assets / dash.scored_assets : 0
  const overdueShare = dash.total_assets ? dash.service_overdue_assets / dash.total_assets : 0
  const pieData = LEVELS.map((k) => ({ name: k, value: dash.levels[k] || 0 })).filter((d) => d.value > 0)
  const areaData = dash.average_risk_by_area.map((a) => ({ area: a.area, average_risk: a.average_risk }))
  const topItems = queue.items.slice(0, 5)
  const flagged = queue.items.filter((i) => i.flagged)
  const inSample = dash.as_of_date < IN_SAMPLE_BEFORE

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold text-slate-800">Dashboard</h1>
        <p className="text-sm text-slate-500">
          Equipment risk overview as of {formatDate(dash.as_of_date)} (simulated snapshot)
        </p>
      </div>

      {inSample && (
        <div role="note" className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-800">
          The model was trained on data from before {formatDate(IN_SAMPLE_BEFORE)}, so scores for this date are optimistic
          (in-sample). Choose a later date for a fairer picture.
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <div className="relative overflow-hidden rounded-2xl bg-gradient-to-r from-navy-700 to-brand-500 p-6 text-white shadow-card md:col-span-2">
          <ShieldAlert className="absolute -right-4 -top-4 opacity-10" size={160} aria-hidden="true" />
          <p className="text-sm text-white/80">Assets flagged for review</p>
          <p data-testid="flagged-count" className="mt-1 text-5xl font-semibold">
            {dash.flagged_assets}
          </p>
          <p className="mt-2 text-sm text-white/80">
            of {dash.scored_assets} scored assets · alert threshold {pct(dash.alert_threshold)}
          </p>
          <div className="mt-4 h-2 rounded-full bg-white/20">
            <div className="h-2 rounded-full bg-white" style={{ width: `${Math.round(flaggedShare * 100)}%` }} />
          </div>
          <div className="mt-4 flex gap-6 text-sm">
            <span>
              High <b>{dash.levels.High}</b>
            </span>
            <span>
              Medium <b>{dash.levels.Medium}</b>
            </span>
            <span>
              Low <b>{dash.levels.Low}</b>
            </span>
          </div>
        </div>

        <StatCard
          icon={WrenchIcon}
          label="Service overdue"
          value={dash.service_overdue_assets}
          sub={`of ${dash.total_assets} assets`}
          testId="overdue-count"
          ring={<Ring fraction={overdueShare} color="#f59e0b" />}
        />
        <StatCard
          icon={Wrench}
          label="Expected failures, next 30 days"
          value={dash.expected_failures_next_30d}
          sub={dash.expected_failures_note}
          testId="expected-failures"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="p-5">
          <CardTitle title="Risk distribution" subtitle="Assets by risk level" />
          <div className="relative">
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie data={pieData} dataKey="value" nameKey="name" innerRadius={55} outerRadius={80} paddingAngle={2}>
                  {pieData.map((d) => (
                    <Cell key={d.name} fill={RISK_COLORS[d.name]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
              <span className="text-2xl font-semibold">{dash.scored_assets}</span>
              <span className="text-xs text-slate-500">scored</span>
            </div>
          </div>
          <div className="mt-2 flex justify-center gap-4 text-xs">
            {LEVELS.map((k) => (
              <span key={k} className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: RISK_COLORS[k] }} />
                {k} {dash.levels[k]}
              </span>
            ))}
          </div>
        </Card>

        <Card className="p-5 lg:col-span-2">
          <CardTitle title="Average risk by area" subtitle="Dashed line = alert threshold. Bars at or above it are amber." />
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={areaData} layout="vertical" margin={{ left: 10, right: 20 }}>
              <XAxis type="number" tickFormatter={(v) => pct(v, 0)} domain={[0, (max) => Math.max(max, dash.alert_threshold * 1.3)]} fontSize={12} />
              <YAxis type="category" dataKey="area" width={140} fontSize={12} />
              <Tooltip formatter={(v) => pct(v)} />
              <ReferenceLine x={dash.alert_threshold} stroke="#64748b" strokeDasharray="4 4" />
              <Bar dataKey="average_risk" radius={[0, 6, 6, 0]}>
                {areaData.map((a) => (
                  <Cell key={a.area} fill={a.average_risk >= dash.alert_threshold ? '#f59e0b' : '#1a8fb8'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <CardTitle
            title="Top of the maintenance queue"
            subtitle="Priority score = risk probability × criticality weight. It ranks work; it is not a probability."
            right={
              <Link to="/queue" className="text-xs font-medium text-brand-600 hover:underline">
                View all
              </Link>
            }
          />
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-left text-sm">
              <thead className="text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-2 pr-3">#</th>
                  <th className="pb-2 pr-3">Asset</th>
                  <th className="pb-2 pr-3">Risk</th>
                  <th className="pb-2 pr-3">Priority</th>
                  <th className="pb-2">Suggested check</th>
                </tr>
              </thead>
              <tbody>
                {topItems.map((i) => (
                  <tr key={i.asset_code} className="border-t border-slate-100">
                    <td className="py-3 pr-3 font-medium">{i.rank}</td>
                    <td className="py-3 pr-3">
                      <p className="font-medium text-slate-800">{i.asset_name}</p>
                      <p className="text-xs text-slate-500">
                        {i.asset_code} · {i.area} · criticality {i.criticality_label}
                      </p>
                    </td>
                    <td className="py-3 pr-3">
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{pct(i.risk_probability)}</span>
                        <RiskBadge level={i.risk_level} />
                      </div>
                    </td>
                    <td className="py-3 pr-3">{i.priority_score.toFixed(2)}</td>
                    <td className="py-3 text-xs text-slate-600">{i.top_check || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {queue.unscored_assets.length > 0 && (
            <p className="mt-3 text-xs text-slate-500">
              {queue.unscored_assets.length} asset(s) have no score on this date ({queue.unscored_assets.join(', ')}), for
              example because they were out of service or were imported and are not scored.
            </p>
          )}
        </Card>

        <Card className="p-5">
          <CardTitle title="Maintenance schedules" subtitle="Inspections recorded by staff" />
          <ul className="space-y-3 text-sm">
            <li className="flex items-center justify-between">
              <span className="flex items-center gap-2 text-slate-600">
                <CalendarCheck size={16} /> Scheduled
              </span>
              <b>{dash.schedules.Scheduled}</b>
            </li>
            <li className="flex items-center justify-between text-slate-600">
              <span className="pl-6">Completed</span>
              <b>{dash.schedules.Completed}</b>
            </li>
            <li className="flex items-center justify-between text-slate-600">
              <span className="pl-6">Deferred</span>
              <b>{dash.schedules.Deferred}</b>
            </li>
            <li className={`flex items-center justify-between ${dash.schedules.scheduled_but_past_due > 0 ? 'text-red-600' : 'text-slate-600'}`}>
              <span className="pl-6">Scheduled but past due</span>
              <b>{dash.schedules.scheduled_but_past_due}</b>
            </li>
          </ul>
        </Card>
      </div>

      <Card className="p-5">
        <CardTitle title="Why these assets were flagged" subtitle="Plain-language explanation from the model. A prompt for inspection, not a confirmed cause." />
        {flagged.length === 0 ? (
          <p className="text-sm text-slate-500">No asset is flagged on this date.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {flagged.map((i) => (
              <li key={i.asset_code} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-start sm:gap-4">
                <div className="flex items-center gap-2 sm:w-56 sm:shrink-0">
                  <RiskBadge level={i.risk_level} />
                  <span className="text-sm font-medium">{i.asset_name}</span>
                </div>
                <p className="text-sm text-slate-600">{i.explanation}</p>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
