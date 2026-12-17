import { Link, useNavigate } from 'react-router-dom'
import {
  Activity, AlertTriangle, ArrowRight, Bug, Check, Gauge, Play, ShieldCheck, ShieldAlert, Timer, X,
} from 'lucide-react'
import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Area, AreaChart,
} from 'recharts'
import { api } from '../lib/api'
import { useAsync } from '../lib/hooks'
import {
  MECHANISM_LABELS, SEVERITY_COLOR, fmtDuration, relTime, runStatusTone, scoreColor, scoreRating, totalFindings,
} from '../lib/format'
import { Badge, Button, Card, EmptyState, PageHeader, ScoreRing, Spinner, StatCard } from '../components/ui'

const axis = { stroke: '#5B6880', fontSize: 11, tickLine: false, axisLine: false }
const tooltipStyle = {
  contentStyle: { background: '#151D2E', border: '1px solid #2A374D', borderRadius: 8, fontSize: 12, color: '#E6EDF7' },
  labelStyle: { color: '#8A97AD' },
  cursor: { fill: 'rgba(0,229,255,0.05)', stroke: 'rgba(0,229,255,0.25)' },
}

export default function DashboardPage() {
  const { data, loading, error } = useAsync(() => api.dashboard())
  const nav = useNavigate()

  if (loading && !data) return <Spinner label="Loading dashboard…" />
  if (error || !data) return <EmptyState icon={<AlertTriangle size={20} />} title="Could not load dashboard">{error}</EmptyState>

  const protectedProfiles = data.profiles.filter((p) => p.enabled === p.total).length
  const status = data.security_score === null ? 'Not assessed' : data.security_score >= 80 ? 'Protected' : data.security_score >= 50 ? 'Partially protected' : 'At risk'
  const statusTone = data.security_score === null ? 'accent' : data.security_score >= 80 ? 'success' : data.security_score >= 50 ? 'warning' : 'critical'

  return (
    <>
      <PageHeader title="Security Dashboard" subtitle="Authentication posture of the built-in local laboratory"
        actions={<Button variant="primary" icon={<Play size={15} />} onClick={() => nav('/tester')}>New assessment</Button>} />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Security tests" value={data.total_tests} icon={<Activity size={16} />}
          hint={<>{data.completed_tests} completed · {data.total_requests.toLocaleString()} lab requests</>} />
        <StatCard label="Vulnerabilities" value={data.vulnerabilities} icon={<Bug size={16} />} tone={data.open_high_critical ? 'critical' : 'success'}
          hint={<><span className="text-critical">{data.open_high_critical}</span> high / critical across all runs</>} />
        <StatCard label="Security score" value={<span style={{ color: scoreColor(data.security_score) }}>{data.security_score ?? '—'}<span className="text-base text-dim">{data.security_score !== null && '/100'}</span></span>}
          icon={<Gauge size={16} />} tone={statusTone as 'success'}
          hint={<>Latest run · {scoreRating(data.security_score)}{data.average_score !== null && <> · avg {data.average_score}</>}</>} />
        <StatCard label="Auth protection" value={<span className="text-xl">{status}</span>}
          icon={data.security_score !== null && data.security_score < 50 ? <ShieldAlert size={16} /> : <ShieldCheck size={16} />} tone={statusTone as 'success'}
          hint={<>{protectedProfiles} of {data.profiles.length} lab profiles fully hardened</>} />
      </div>

      {data.total_tests === 0 ? (
        <Card className="mt-4">
          <EmptyState icon={<Play size={20} />} title="No assessments yet">
            Run your first assessment against the built-in lab to populate charts and findings.
            <div className="mt-4"><Button variant="primary" onClick={() => nav('/tester')} icon={<Play size={15} />}>Open Authentication Tester</Button></div>
          </EmptyState>
        </Card>
      ) : (
        <>
          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2" title="Response times" icon={<Timer size={15} />}
              actions={data.response_source && <Link to={`/tester?id=${data.response_source.id}`} className="text-xs text-muted hover:text-accent">{data.response_source.name}</Link>}>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.response_times} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
                    <defs>
                      <linearGradient id="rt" x1="0" x2="0" y1="0" y2="1">
                        <stop offset="0%" stopColor="#00E5FF" stopOpacity={0.22} />
                        <stop offset="100%" stopColor="#00E5FF" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid stroke="#1F2A3D" vertical={false} />
                    <XAxis dataKey="n" {...axis} />
                    <YAxis {...axis} unit="ms" width={58} />
                    <Tooltip {...tooltipStyle} formatter={(v) => [`${Number(v).toFixed(1)} ms`, 'Response']}
                      labelFormatter={(n, p) => `Request #${n} · ${p?.[0]?.payload?.check ?? ''} · HTTP ${p?.[0]?.payload?.status ?? ''}`} />
                    <Area type="monotone" dataKey="ms" stroke="#00E5FF" strokeWidth={1.6} fill="url(#rt)" dot={false} isAnimationActive />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card title="Vulnerability severity" icon={<Bug size={15} />}>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.severity} margin={{ top: 6, right: 4, left: -24, bottom: 0 }}>
                    <CartesianGrid stroke="#1F2A3D" vertical={false} />
                    <XAxis dataKey="severity" {...axis} tickFormatter={(s: string) => s[0].toUpperCase() + s.slice(1)} />
                    <YAxis {...axis} allowDecimals={false} />
                    <Tooltip {...tooltipStyle} formatter={(v) => [v, 'Findings']} />
                    <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={34}>
                      {data.severity.map((s) => <Cell key={s.severity} fill={SEVERITY_COLOR[s.severity]} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-3 grid grid-cols-5 gap-1 text-center">
                {data.severity.map((s) => (
                  <Link key={s.severity} to={`/vulnerabilities?severity=${s.severity}`} className="rounded-md py-1.5 transition-colors hover:bg-white/5">
                    <div className="tabular text-base font-semibold" style={{ color: SEVERITY_COLOR[s.severity] }}>{s.count}</div>
                    <div className="text-[10px] uppercase tracking-wider text-dim">{s.severity}</div>
                  </Link>
                ))}
              </div>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2" title="Authentication protection status" icon={<ShieldCheck size={15} />}
              actions={<Link to="/lab" className="text-xs text-muted hover:text-accent">Configure lab →</Link>} bodyClass="p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-line text-left text-[11px] uppercase tracking-wider text-dim">
                      <th className="px-4 py-2.5 font-medium">Profile</th>
                      {Object.keys(MECHANISM_LABELS).map((k) => <th key={k} className="px-2 py-2.5 text-center font-medium">{MECHANISM_LABELS[k]}</th>)}
                      <th className="px-4 py-2.5 text-right font-medium">Score</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.profiles.map((p) => (
                      <tr key={p.id} className="border-b border-line/60 last:border-0 hover:bg-white/[0.02]">
                        <td className="px-4 py-2.5 font-medium">{p.name}<div className="text-[11px] text-dim">{p.enabled}/{p.total} enabled</div></td>
                        {Object.keys(MECHANISM_LABELS).map((k) => (
                          <td key={k} className="px-2 py-2.5 text-center">
                            {p.mechanisms[k]
                              ? <Check size={15} className="mx-auto text-success" aria-label="enabled" />
                              : <X size={15} className="mx-auto text-critical/80" aria-label="disabled" />}
                          </td>
                        ))}
                        <td className="tabular px-4 py-2.5 text-right font-semibold" style={{ color: scoreColor(p.latest_score) }}>{p.latest_score ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            <Card title="Score trend" icon={<Gauge size={15} />}>
              <div className="flex items-center gap-4">
                <ScoreRing score={data.security_score} size={96} />
                <div className="text-sm">
                  <div className="font-semibold" style={{ color: scoreColor(data.security_score) }}>{scoreRating(data.security_score)}</div>
                  <div className="mt-1 text-xs text-muted">Latest completed assessment. 100 minus weighted findings (critical 25 · high 15 · medium 8 · low 3).</div>
                </div>
              </div>
              <div className="mt-3 h-28">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.score_trend} margin={{ top: 6, right: 6, left: -28, bottom: 0 }}>
                    <CartesianGrid stroke="#1F2A3D" vertical={false} />
                    <XAxis dataKey="label" {...axis} />
                    <YAxis domain={[0, 100]} {...axis} />
                    <Tooltip {...tooltipStyle} formatter={(v) => [v, 'Score']} labelFormatter={(_l, p) => p?.[0]?.payload?.profile ?? ''} />
                    <Line type="monotone" dataKey="score" stroke="#00E5FF" strokeWidth={2} dot={{ r: 3, fill: '#00E5FF' }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          <Card className="mt-4" title="Recent test history" icon={<Activity size={15} />} bodyClass="p-0"
            actions={<Link to="/history" className="inline-flex items-center gap-1 text-xs text-muted hover:text-accent">View all <ArrowRight size={12} /></Link>}>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-line text-left text-[11px] uppercase tracking-wider text-dim">
                    <th className="px-4 py-2.5 font-medium">Assessment</th><th className="px-4 py-2.5 font-medium">Profile</th>
                    <th className="px-4 py-2.5 font-medium">Status</th><th className="px-4 py-2.5 text-right font-medium">Findings</th>
                    <th className="px-4 py-2.5 text-right font-medium">Score</th><th className="px-4 py-2.5 text-right font-medium">Duration</th>
                    <th className="px-4 py-2.5 text-right font-medium">When</th>
                  </tr>
                </thead>
                <tbody>
                  {data.recent.map((a) => (
                    <tr key={a.id} onClick={() => nav(a.status === 'completed' ? `/reports?id=${a.id}` : `/tester?id=${a.id}`)}
                      className="cursor-pointer border-b border-line/60 last:border-0 hover:bg-white/[0.03]">
                      <td className="px-4 py-2.5"><span className="font-mono text-xs text-dim">#{a.id}</span> <span className="font-medium">{a.name}</span></td>
                      <td className="px-4 py-2.5 text-muted">{a.profile_name}</td>
                      <td className="px-4 py-2.5"><Badge tone={runStatusTone(a.status)} dot pulse={a.status === 'running'}>{a.status}</Badge></td>
                      <td className="tabular px-4 py-2.5 text-right">{totalFindings(a.finding_counts)}</td>
                      <td className="tabular px-4 py-2.5 text-right font-semibold" style={{ color: scoreColor(a.score) }}>{a.score ?? '—'}</td>
                      <td className="tabular px-4 py-2.5 text-right text-muted">{fmtDuration(a.started_at, a.finished_at)}</td>
                      <td className="px-4 py-2.5 text-right text-muted">{relTime(a.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </>
  )
}
