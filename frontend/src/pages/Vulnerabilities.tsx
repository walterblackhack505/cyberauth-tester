import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Bug, Layers, Search } from 'lucide-react'
import { api } from '../lib/api'
import { useAsync, useDebounced } from '../lib/hooks'
import { SEVERITIES, SEVERITY_COLOR, relTime } from '../lib/format'
import type { Severity } from '../lib/types'
import { FindingCard } from '../components/FindingCard'
import { Card, EmptyState, PageHeader, Spinner, Toggle, cx, inputCls } from '../components/ui'

export default function VulnerabilitiesPage() {
  const [params, setParams] = useSearchParams()
  const severity = (params.get('severity') ?? '') as Severity | ''
  const [search, setSearch] = useState('')
  const [latestOnly, setLatestOnly] = useState(true)
  const [grouped, setGrouped] = useState(true)
  const q = useDebounced(search)
  const all = useAsync(() => api.findings({ search: q, latest_only: latestOnly }), [q, latestOnly])

  const counts = useMemo(() => {
    const c: Record<string, number> = {}
    all.data?.forEach((f) => { c[f.severity] = (c[f.severity] ?? 0) + 1 })
    return c
  }, [all.data])
  const list = useMemo(() => (all.data ?? []).filter((f) => !severity || f.severity === severity), [all.data, severity])

  const groups = useMemo(() => {
    const m = new Map<string, typeof list>()
    list.forEach((f) => m.set(f.key, [...(m.get(f.key) ?? []), f]))
    return [...m.values()]
  }, [list])

  return (
    <>
      <PageHeader title="Vulnerabilities" subtitle="Findings detected across assessments, mapped to CWE and OWASP" />

      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <button onClick={() => setParams({})}
          className={cx('rounded-xl border bg-panel px-4 py-3 text-left transition-colors', !severity ? 'border-accent/60' : 'border-line hover:border-line-2')}>
          <div className="text-[11px] uppercase tracking-wider text-dim">All</div>
          <div className="tabular mt-1 text-2xl font-semibold">{all.data?.length ?? '—'}</div>
        </button>
        {SEVERITIES.map((s) => (
          <button key={s} onClick={() => setParams(severity === s ? {} : { severity: s })}
            className={cx('rounded-xl border bg-panel px-4 py-3 text-left transition-colors', severity === s ? 'border-accent/60' : 'border-line hover:border-line-2')}>
            <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-dim">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: SEVERITY_COLOR[s] }} />{s}
            </div>
            <div className="tabular mt-1 text-2xl font-semibold" style={{ color: counts[s] ? SEVERITY_COLOR[s] : undefined }}>{counts[s] ?? 0}</div>
          </button>
        ))}
      </div>

      <Card bodyClass="p-3">
        <div className="flex flex-wrap items-center gap-4">
          <div className="relative min-w-[220px] flex-1">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-dim" />
            <input className={cx(inputCls, 'pl-9')} placeholder="Search by name, CWE or OWASP category…" value={search} onChange={(e) => setSearch(e.target.value)} maxLength={100} />
          </div>
          <label className="flex items-center gap-2 text-sm text-muted"><Toggle checked={latestOnly} onChange={setLatestOnly} label="Latest only" /> Latest run per profile</label>
          <label className="flex items-center gap-2 text-sm text-muted"><Toggle checked={grouped} onChange={setGrouped} label="Group" /> Group duplicates</label>
        </div>
      </Card>

      <div className="mt-4 space-y-2">
        {all.loading && !all.data ? <Spinner /> : list.length === 0 ? (
          <Card><EmptyState icon={<Bug size={20} />} title="No vulnerabilities found">
            {all.data?.length ? 'No findings match the current filters.' : <>Run an assessment from the <Link to="/tester" className="text-accent hover:underline">Authentication Tester</Link>.</>}
          </EmptyState></Card>
        ) : grouped ? groups.map((g) => (
          <FindingCard key={g[0].key} finding={g[0]} meta={
            <span className="inline-flex items-center gap-1"><Layers size={11} />
              {g.length > 1 ? `${g.length} occurrences · ${[...new Set(g.map((f) => f.profile_name))].join(', ')}` : <>{g[0].profile_name} · <Link onClick={(e) => e.stopPropagation()} to={`/reports?id=${g[0].assessment_id}`} className="hover:text-accent">#{g[0].assessment_id}</Link> · {relTime(g[0].created_at)}</>}
            </span>} />
        )) : list.map((f) => (
          <FindingCard key={f.id} finding={f} meta={<span>{f.profile_name} · <Link onClick={(e) => e.stopPropagation()} to={`/reports?id=${f.assessment_id}`} className="hover:text-accent">#{f.assessment_id} {f.assessment_name}</Link> · {relTime(f.created_at)}</span>} />
        ))}
      </div>
    </>
  )
}
