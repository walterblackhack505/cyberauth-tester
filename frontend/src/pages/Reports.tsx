import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Braces, CheckCircle2, FileDown, FileText, MinusCircle, AlertTriangle, ShieldAlert, XCircle } from 'lucide-react'
import { api } from '../lib/api'
import { useAsync } from '../lib/hooks'
import { MECHANISM_LABELS, SEVERITIES, SEVERITY_COLOR, fmtDate, scoreColor } from '../lib/format'
import type { CheckStatus } from '../lib/types'
import { FindingCard } from '../components/FindingCard'
import { Badge, Card, EmptyState, LinkButton, PageHeader, ScoreRing, Spinner, cx } from '../components/ui'

const ICON: Record<CheckStatus, React.ReactNode> = {
  passed: <CheckCircle2 size={15} className="text-success" />, failed: <XCircle size={15} className="text-critical" />,
  warning: <AlertTriangle size={15} className="text-warning" />, error: <ShieldAlert size={15} className="text-critical" />,
  skipped: <MinusCircle size={15} className="text-dim" />,
}

export default function ReportsPage() {
  const [params, setParams] = useSearchParams()
  const list = useAsync(() => api.assessments({ limit: 200 }))
  const finished = (list.data?.items ?? []).filter((a) => a.status !== 'running' && a.status !== 'queued')
  const [id, setId] = useState<number | null>(params.get('id') ? Number(params.get('id')) : null)

  useEffect(() => { if (id === null && finished[0]) setId(finished[0].id) }, [finished, id])
  const report = useAsync(() => (id ? api.report(id) : Promise.resolve(null)), [id])

  const select = (n: number) => { setId(n); setParams({ id: String(n) }, { replace: true }) }

  if (list.loading && !list.data) return <Spinner />
  if (finished.length === 0) return (
    <>
      <PageHeader title="Reports" subtitle="Professional assessment reports with PDF and JSON export" />
      <Card><EmptyState icon={<FileText size={20} />} title="No reports yet">Complete an assessment in the <Link to="/tester" className="text-accent hover:underline">Authentication Tester</Link> to generate a report.</EmptyState></Card>
    </>
  )

  const r = report.data
  return (
    <>
      <PageHeader title="Reports" subtitle="Professional assessment reports with PDF and JSON export"
        actions={id && <>
          <LinkButton href={api.reportJsonUrl(id)} download icon={<Braces size={15} />}>Export JSON</LinkButton>
          <a href={api.reportPdfUrl(id)} download className="inline-flex h-9 items-center gap-2 rounded-lg bg-accent px-3.5 text-sm font-semibold text-[#04121A] hover:bg-[#5CF0FF]"><FileDown size={15} />Export PDF</a>
        </>} />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[280px_minmax(0,1fr)]">
        <Card title="Assessments" icon={<FileText size={15} />} bodyClass="p-2 max-h-[75vh] overflow-y-auto">
          {finished.map((a) => (
            <button key={a.id} onClick={() => select(a.id)}
              className={cx('mb-1 w-full rounded-lg px-3 py-2 text-left transition-colors', a.id === id ? 'bg-accent/10' : 'hover:bg-white/[0.03]')}>
              <div className="flex items-center justify-between gap-2">
                <span className={cx('truncate text-[13px] font-medium', a.id === id && 'text-accent')}>{a.name}</span>
                <span className="tabular text-sm font-semibold" style={{ color: scoreColor(a.score) }}>{a.score ?? '—'}</span>
              </div>
              <div className="mt-0.5 text-[11px] text-dim">#{a.id} · {a.profile_name} · {fmtDate(a.created_at)}</div>
            </button>
          ))}
        </Card>

        {report.loading || !r ? <Spinner label="Building report…" /> : (
          <div className="min-w-0 space-y-4">
            <Card>
              <div className="flex flex-wrap items-start gap-6">
                <ScoreRing score={r.summary.security_score} />
                <div className="min-w-[240px] flex-1">
                  <div className="font-mono text-[11px] uppercase tracking-[0.18em] text-accent">Authentication security assessment</div>
                  <h2 className="mt-1 text-xl font-semibold">{r.assessment.name}</h2>
                  <p className="mt-1 text-sm text-muted">{r.scope.target}. {r.scope.note}</p>
                  <div className="mt-3 grid grid-cols-2 gap-x-6 gap-y-1.5 text-sm sm:grid-cols-4">
                    <Meta k="Rating" v={<span style={{ color: scoreColor(r.summary.security_score) }}>{r.summary.rating}</span>} />
                    <Meta k="Status" v={<span className="capitalize">{r.assessment.status}</span>} />
                    <Meta k="Duration" v={r.assessment.duration_seconds !== null ? `${r.assessment.duration_seconds}s` : '—'} />
                    <Meta k="Requests" v={r.assessment.total_requests} />
                    <Meta k="Started" v={fmtDate(r.assessment.started_at)} />
                    <Meta k="Avg response" v={r.assessment.avg_response_ms !== null ? `${r.assessment.avg_response_ms} ms` : '—'} />
                    <Meta k="Findings" v={r.summary.total_findings} />
                    <Meta k="Report" v={`v${r.report_version}`} />
                  </div>
                </div>
              </div>
              <div className="mt-5 grid grid-cols-5 gap-2">
                {SEVERITIES.map((s) => (
                  <div key={s} className="rounded-lg border border-line bg-bg/40 px-3 py-2" style={{ borderTop: `2px solid ${SEVERITY_COLOR[s]}` }}>
                    <div className="text-[10px] uppercase tracking-wider text-dim">{s}</div>
                    <div className="tabular text-xl font-semibold" style={{ color: r.summary.by_severity[s] ? SEVERITY_COLOR[s] : undefined }}>{r.summary.by_severity[s]}</div>
                  </div>
                ))}
              </div>
            </Card>

            <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_260px]">
              <Card title="Checks executed" bodyClass="p-0">
                <table className="w-full text-sm">
                  <tbody>
                    {r.checks.map((c) => (
                      <tr key={c.id} className="border-b border-line/60 align-top last:border-0">
                        <td className="w-6 py-2.5 pl-4">{ICON[c.status]}</td>
                        <td className="px-3 py-2.5"><div className="font-medium">{c.name}</div><div className="mt-0.5 text-xs text-muted">{c.summary}</div></td>
                        <td className="whitespace-nowrap py-2.5 pr-4 text-right font-mono text-[11px] text-dim">{c.requests} req</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>
              <Card title={`Profile: ${r.assessment.profile.name}`}>
                <ul className="space-y-1.5 text-sm">
                  {Object.entries(r.assessment.profile.mechanisms).map(([k, v]) => (
                    <li key={k} className="flex items-center justify-between">
                      <span className="text-muted">{MECHANISM_LABELS[k] ?? k}</span>
                      <Badge tone={v ? 'success' : 'critical'}>{v ? 'on' : 'off'}</Badge>
                    </li>
                  ))}
                </ul>
              </Card>
            </div>

            <Card title={`Vulnerability details (${r.vulnerabilities.length})`} icon={<ShieldAlert size={15} />}>
              {r.vulnerabilities.length === 0
                ? <EmptyState icon={<CheckCircle2 size={20} />} title="No vulnerabilities identified">All executed checks passed for this profile.</EmptyState>
                : <div className="space-y-2">{r.vulnerabilities.map((v, i) => (
                  <FindingCard key={v.id} finding={v} defaultOpen={i === 0} meta={<span className="font-mono">{v.id}</span>} />
                ))}</div>}
            </Card>
          </div>
        )}
      </div>
    </>
  )
}

function Meta({ k, v }: { k: string; v: React.ReactNode }) {
  return <div><div className="text-[10px] uppercase tracking-wider text-dim">{k}</div><div>{v}</div></div>
}
