import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  CheckCircle2, CircleDashed, FileText, FlaskConical, Gauge, ListChecks, Lock, Play, ShieldAlert, Square, Timer, XCircle, AlertTriangle, MinusCircle,
} from 'lucide-react'
import { Line, LineChart, ResponsiveContainer, Tooltip, YAxis } from 'recharts'
import { api } from '../lib/api'
import { useAsync } from '../lib/hooks'
import { checkStatusTone, runStatusTone, scoreColor, sortBySeverity } from '../lib/format'
import type { AssessmentDetail, CheckStatus, RunStatus, TestEvent } from '../lib/types'
import { Console } from '../components/Console'
import { FindingCard } from '../components/FindingCard'
import { useToast } from '../components/Toast'
import { Badge, Button, Card, Field, PageHeader, ProgressBar, Spinner, cx, inputCls } from '../components/ui'

const STATUS_ICON: Record<CheckStatus, React.ReactNode> = {
  passed: <CheckCircle2 size={15} className="text-success" />,
  failed: <XCircle size={15} className="text-critical" />,
  warning: <AlertTriangle size={15} className="text-warning" />,
  error: <ShieldAlert size={15} className="text-critical" />,
  skipped: <MinusCircle size={15} className="text-dim" />,
}

export default function TesterPage() {
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const profiles = useAsync(() => api.profiles())
  const checks = useAsync(() => api.checks())
  const settings = useAsync(() => api.settings())

  const [profileId, setProfileId] = useState<number | null>(null)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [name, setName] = useState('')
  const [starting, setStarting] = useState(false)

  const [activeId, setActiveId] = useState<number | null>(params.get('id') ? Number(params.get('id')) : null)
  const [events, setEvents] = useState<TestEvent[]>([])
  const [status, setStatus] = useState<RunStatus | null>(null)
  const [progress, setProgress] = useState(0)
  const [detail, setDetail] = useState<AssessmentDetail | null>(null)
  const lastSeq = useRef(0)

  useEffect(() => {
    if (checks.data && selected.size === 0) setSelected(new Set(checks.data.map((c) => c.id)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [checks.data])
  useEffect(() => {
    if (profiles.data && profileId === null) {
      const fromUrl = Number(params.get('profile'))
      setProfileId(profiles.data.find((p) => p.id === fromUrl)?.id ?? profiles.data.find((p) => p.slug === 'vulnerable')?.id ?? profiles.data[0]?.id ?? null)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profiles.data])

  // Re-attach to a running assessment when the page is opened without ?id
  useEffect(() => {
    if (activeId !== null) return
    api.assessments({ status: 'running', limit: 1 }).then((r) => {
      if (r.items[0]) setActiveId(r.items[0].id)
    }).catch(() => {})
  }, [activeId])

  // Poll events + detail for the active assessment
  useEffect(() => {
    if (activeId === null) return
    let cancelled = false
    let timer: ReturnType<typeof setTimeout>
    lastSeq.current = 0
    setEvents([])
    setDetail(null)
    setStatus(null)
    setProgress(0)
    let tick = 0
    const poll = async () => {
      try {
        const page = await api.events(activeId, lastSeq.current)
        if (cancelled) return
        if (page.events.length) {
          lastSeq.current = page.events[page.events.length - 1].seq
          setEvents((prev) => [...prev, ...page.events].slice(-3000))
        }
        setStatus(page.status)
        setProgress(page.progress)
        const live = page.status === 'running' || page.status === 'queued'
        if (!live || tick % 3 === 0) setDetail(await api.assessment(activeId))
        tick++
        if (live || page.events.length === 500) timer = setTimeout(poll, 400)
      } catch (e) {
        if (!cancelled) toast('error', e instanceof Error ? e.message : 'Failed to load events')
      }
    }
    void poll()
    return () => { cancelled = true; clearTimeout(timer) }
  }, [activeId, toast])

  const running = status === 'running' || status === 'queued'

  const start = useCallback(async () => {
    if (!profileId || selected.size === 0) return
    setStarting(true)
    try {
      const order = (checks.data ?? []).map((c) => c.id).filter((id) => selected.has(id))
      const a = await api.startAssessment({ profile_id: profileId, checks: order, name: name.trim() || undefined })
      setActiveId(a.id)
      setParams({ id: String(a.id) }, { replace: true })
      toast('info', `Assessment #${a.id} started`)
    } catch (e) {
      toast('error', e instanceof Error ? e.message : 'Could not start assessment')
    } finally {
      setStarting(false)
    }
  }, [profileId, selected, name, checks.data, setParams, toast])

  const stop = async () => {
    if (!activeId) return
    try { await api.stopAssessment(activeId); toast('info', 'Stop requested') }
    catch (e) { toast('error', e instanceof Error ? e.message : 'Could not stop') }
  }

  const reqEvents = useMemo(() => events.filter((e) => e.kind === 'request'), [events])
  const protections = useMemo(() => events.filter((e) => e.kind === 'protection').length, [events])
  const avgMs = reqEvents.length ? reqEvents.reduce((s, e) => s + (e.elapsed_ms ?? 0), 0) / reqEvents.length : null
  const spark = useMemo(() => reqEvents.slice(-120).map((e, i) => ({ i, ms: e.elapsed_ms })), [reqEvents])
  const budget = settings.data?.max_requests_per_run ?? 200
  const selectedProfile = profiles.data?.find((p) => p.id === profileId)

  if (profiles.loading || checks.loading) return <Spinner />

  return (
    <>
      <PageHeader title="Authentication Tester" subtitle="Bounded security checks against the built-in local lab — synthetic credentials only" />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[360px_minmax(0,1fr)]">
        {/* Configuration */}
        <div className="space-y-4">
          <Card title="Target lab profile" icon={<FlaskConical size={15} />}>
            <div className="space-y-2">
              {profiles.data?.map((p) => {
                const enabled = Object.values(p.mechanisms).filter(Boolean).length
                const total = Object.keys(p.mechanisms).length
                return (
                  <button key={p.id} disabled={running} onClick={() => setProfileId(p.id)}
                    className={cx('w-full rounded-lg border px-3 py-2.5 text-left transition-colors disabled:opacity-60',
                      profileId === p.id ? 'border-accent/60 bg-accent/[0.06]' : 'border-line hover:border-line-2')}>
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-medium">{p.name}</span>
                      <span className={cx('font-mono text-[11px]', enabled === total ? 'text-success' : enabled === 0 ? 'text-critical' : 'text-warning')}>{enabled}/{total}</span>
                    </div>
                    <div className="mt-1.5 flex gap-0.5">
                      {Object.entries(p.mechanisms).map(([k, v]) => <span key={k} title={k} className={cx('h-1 flex-1 rounded-full', v ? 'bg-success/70' : 'bg-critical/50')} />)}
                    </div>
                  </button>
                )
              })}
            </div>
            <div className="mt-3 flex items-start gap-2 rounded-md bg-bg/60 p-2.5 text-[11px] text-muted">
              <Lock size={13} className="mt-px shrink-0 text-accent" />
              The lab runs in-process and is never exposed on the network. External targets are not supported.
            </div>
          </Card>

          <Card title="Security checks" icon={<ListChecks size={15} />}
            actions={<div className="flex gap-2 text-xs">
              <button className="text-muted hover:text-accent" disabled={running} onClick={() => setSelected(new Set(checks.data?.map((c) => c.id)))}>All</button>
              <button className="text-muted hover:text-accent" disabled={running} onClick={() => setSelected(new Set())}>None</button>
            </div>}>
            <ul className="space-y-0.5">
              {checks.data?.map((c) => (
                <li key={c.id}>
                  <label title={c.description} className={cx('flex cursor-pointer items-center gap-2.5 rounded-md px-2 py-1.5 text-sm hover:bg-white/[0.03]', running && 'pointer-events-none opacity-60')}>
                    <input type="checkbox" className="h-3.5 w-3.5 accent-[#00E5FF]" checked={selected.has(c.id)}
                      onChange={(e) => setSelected((s) => { const n = new Set(s); if (e.target.checked) n.add(c.id); else n.delete(c.id); return n })} />
                    <span className="flex-1">{c.name}</span>
                    {detail?.check_results.find((r) => r.check_id === c.id) && STATUS_ICON[detail.check_results.find((r) => r.check_id === c.id)!.status]}
                  </label>
                </li>
              ))}
            </ul>
            <div className="mt-3 border-t border-line pt-3">
              <Field label="Assessment name (optional)">
                <input className={inputCls} value={name} maxLength={120} disabled={running} onChange={(e) => setName(e.target.value)}
                  placeholder={selectedProfile ? `${selectedProfile.name} assessment` : ''} />
              </Field>
              <div className="mt-2 font-mono text-[11px] text-dim">
                budget {budget} req · {settings.data?.failed_login_attempts} failed / {settings.data?.lockout_attempts} lockout attempts · {settings.data?.request_interval_ms}ms interval · <Link to="/settings" className="text-accent hover:underline">edit</Link>
              </div>
              <div className="mt-3 flex gap-2">
                <Button variant="primary" className="flex-1" icon={<Play size={15} />} loading={starting}
                  disabled={running || !profileId || selected.size === 0} onClick={start}>Start test</Button>
                <Button variant="danger" icon={<Square size={13} />} disabled={!running} onClick={stop}>Stop</Button>
              </div>
            </div>
          </Card>
        </div>

        {/* Live run */}
        <div className="min-w-0 space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Mini label="Status" value={status ? <Badge tone={runStatusTone(status)} dot pulse={running}>{status}</Badge> : <span className="text-dim">idle</span>} />
            <Mini label="Requests" value={<>{reqEvents.length}<span className="text-sm text-dim"> / {detail?.limits?.max_requests_per_run ?? budget}</span></>} />
            <Mini label="Avg response" value={avgMs !== null ? <>{avgMs.toFixed(1)}<span className="text-sm text-dim"> ms</span></> : '—'} />
            <Mini label="Protection events" value={<span className={protections ? 'text-accent' : ''}>{protections}</span>} />
          </div>

          <div className="rounded-xl border border-line bg-panel px-4 py-3">
            <div className="mb-2 flex items-center justify-between text-xs">
              <span className="text-muted">{detail ? <>#{detail.id} · <span className="text-ink">{detail.name}</span></> : 'No assessment selected'}</span>
              <span className="tabular font-mono text-dim">{Math.round(progress * 100)}%</span>
            </div>
            <ProgressBar value={progress} tone={status === 'stopped' ? 'warning' : status === 'failed' ? 'critical' : status === 'completed' ? 'success' : 'accent'} />
          </div>

          <Console events={events} running={running} onClear={running ? undefined : () => setEvents([])} />

          {spark.length > 1 && (
            <Card title="Live response times" icon={<Timer size={15} />} bodyClass="px-2 py-2">
              <div className="h-24">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={spark} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                    <YAxis stroke="#5B6880" fontSize={10} tickLine={false} axisLine={false} unit="ms" width={56} />
                    <Tooltip contentStyle={{ background: '#151D2E', border: '1px solid #2A374D', borderRadius: 8, fontSize: 12 }}
                      formatter={(v) => [`${Number(v).toFixed(1)} ms`, 'Response']} labelFormatter={() => ''} />
                    <Line type="monotone" dataKey="ms" stroke="#00E5FF" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          {detail && detail.check_results.length > 0 && (
            <Card title="Check results" icon={<CircleDashed size={15} />}
              actions={detail.status === 'completed' && (
                <div className="flex items-center gap-3">
                  <span className="flex items-center gap-1.5 text-xs text-muted"><Gauge size={13} /> Score <b className="tabular text-sm" style={{ color: scoreColor(detail.score) }}>{detail.score}</b></span>
                  <Link to={`/reports?id=${detail.id}`} className="inline-flex items-center gap-1 text-xs text-accent hover:underline"><FileText size={13} /> Full report</Link>
                </div>
              )}>
              <div className="grid gap-2 md:grid-cols-2">
                {detail.check_results.map((r) => (
                  <div key={r.check_id} className="rounded-lg border border-line bg-bg/40 px-3 py-2.5">
                    <div className="flex items-center gap-2">
                      {STATUS_ICON[r.status]}
                      <span className="flex-1 text-sm font-medium">{r.name}</span>
                      <Badge tone={checkStatusTone(r.status)}>{r.status}</Badge>
                    </div>
                    <p className="mt-1.5 text-xs leading-relaxed text-muted">{r.summary}</p>
                    <div className="mt-1 font-mono text-[10px] text-dim">{r.requests} req · {(r.duration_ms / 1000).toFixed(2)}s</div>
                  </div>
                ))}
              </div>
            </Card>
          )}

          {detail && detail.findings.length > 0 && (
            <Card title={`Detected vulnerabilities (${detail.findings.length})`} icon={<ShieldAlert size={15} />}>
              <div className="space-y-2">
                {sortBySeverity(detail.findings).map((f) => <FindingCard key={f.id} finding={f} />)}
              </div>
            </Card>
          )}
        </div>
      </div>
    </>
  )
}

function Mini({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-line bg-panel px-4 py-3">
      <div className="text-[11px] uppercase tracking-wider text-dim">{label}</div>
      <div className="tabular mt-1 text-xl font-semibold">{value}</div>
    </div>
  )
}
