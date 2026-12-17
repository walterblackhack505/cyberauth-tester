import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowDown, ArrowUp, Braces, Eye, FileDown, History, Search, Terminal, Trash2 } from 'lucide-react'
import { api } from '../lib/api'
import { useAsync, useDebounced } from '../lib/hooks'
import { SEVERITIES, SEVERITY_COLOR, fmtDate, fmtDuration, runStatusTone, scoreColor } from '../lib/format'
import type { AssessmentSummary } from '../lib/types'
import { useToast } from '../components/Toast'
import { Badge, Card, ConfirmDialog, EmptyState, PageHeader, Spinner, cx, inputCls } from '../components/ui'

type SortKey = 'created_at' | 'name' | 'score' | 'findings' | 'total_requests'

export default function HistoryPage() {
  const toast = useToast()
  const nav = useNavigate()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [profileId, setProfileId] = useState('')
  const [sort, setSort] = useState<SortKey>('created_at')
  const [order, setOrder] = useState<'asc' | 'desc'>('desc')
  const [toDelete, setToDelete] = useState<AssessmentSummary | null>(null)
  const [deleting, setDeleting] = useState(false)
  const q = useDebounced(search)
  const profiles = useAsync(() => api.profiles())
  const list = useAsync(() => api.assessments({ search: q, status, profile_id: profileId ? Number(profileId) : undefined, sort, order, limit: 200 }),
    [q, status, profileId, sort, order])

  const toggleSort = (k: SortKey) => {
    if (sort === k) setOrder((o) => (o === 'asc' ? 'desc' : 'asc'))
    else { setSort(k); setOrder(k === 'name' ? 'asc' : 'desc') }
  }
  const remove = async () => {
    if (!toDelete) return
    setDeleting(true)
    try { await api.deleteAssessment(toDelete.id); toast('success', `Deleted assessment #${toDelete.id}`); setToDelete(null); await list.reload(true) }
    catch (e) { toast('error', e instanceof Error ? e.message : 'Delete failed') } finally { setDeleting(false) }
  }

  const Th = ({ k, children, right }: { k?: SortKey; children: React.ReactNode; right?: boolean }) => (
    <th className={cx('px-4 py-2.5 font-medium', right && 'text-right')}>
      {k ? (
        <button onClick={() => toggleSort(k)} className={cx('inline-flex items-center gap-1 uppercase tracking-wider hover:text-ink', sort === k && 'text-accent')}>
          {children}{sort === k && (order === 'asc' ? <ArrowUp size={11} /> : <ArrowDown size={11} />)}
        </button>
      ) : children}
    </th>
  )

  return (
    <>
      <PageHeader title="Test History" subtitle="All stored security assessments (SQLite)" />
      <Card bodyClass="p-3">
        <div className="flex flex-wrap gap-3">
          <div className="relative min-w-[220px] flex-1">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-dim" />
            <input className={cx(inputCls, 'pl-9')} placeholder="Search by assessment or profile name…" value={search} maxLength={100} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <div className="w-full sm:w-44"><select className={inputCls} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status filter">
            <option value="">All statuses</option>
            {['completed', 'running', 'stopped', 'failed'].map((s) => <option key={s} value={s}>{s[0].toUpperCase() + s.slice(1)}</option>)}
          </select></div>
          <div className="w-full sm:w-52"><select className={inputCls} value={profileId} onChange={(e) => setProfileId(e.target.value)} aria-label="Profile filter">
            <option value="">All profiles</option>
            {profiles.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select></div>
        </div>
      </Card>

      <Card className="mt-4" bodyClass="p-0">
        {list.loading && !list.data ? <Spinner /> : !list.data?.items.length ? (
          <EmptyState icon={<History size={20} />} title="No assessments found">{q || status || profileId ? 'Try clearing the filters.' : 'Completed assessments appear here.'}</EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[920px] text-sm">
              <thead>
                <tr className="border-b border-line text-left text-[11px] uppercase tracking-wider text-dim">
                  <Th k="name">Assessment</Th><Th>Status</Th><Th k="findings">Findings</Th>
                  <Th k="score" right>Score</Th><Th k="total_requests" right>Requests</Th>
                  <Th k="created_at" right>Date</Th><Th right>Actions</Th>
                </tr>
              </thead>
              <tbody>
                {list.data.items.map((a) => {
                  const total = Object.values(a.finding_counts).reduce((x, y) => x + (y ?? 0), 0)
                  const done = a.status !== 'running' && a.status !== 'queued'
                  return (
                    <tr key={a.id} className="border-b border-line/60 last:border-0 hover:bg-white/[0.02]">
                      <td className="max-w-[250px] px-4 py-2.5">
                        <div className="truncate" title={a.name}><span className="font-mono text-xs text-dim">#{a.id}</span> <span className="font-medium">{a.name}</span></div>
                        <div className="truncate text-xs text-muted">{a.profile_name}</div>
                        {a.error && <div className="truncate text-[11px] text-critical" title={a.error}>{a.error}</div>}
                      </td>
                      <td className="px-4 py-2.5"><Badge tone={runStatusTone(a.status)} dot pulse={a.status === 'running'}>{a.status}</Badge></td>
                      <td className="px-4 py-2.5">
                        <div className="flex items-center gap-3">
                          <div className="flex h-2 w-20 overflow-hidden rounded-full bg-line">
                            {total > 0 && SEVERITIES.map((s) => a.finding_counts[s]
                              ? <span key={s} title={`${a.finding_counts[s]} ${s}`} style={{ width: `${(a.finding_counts[s]! / total) * 100}%`, backgroundColor: SEVERITY_COLOR[s] }} />
                              : null)}
                          </div>
                          <span className="tabular w-6 text-right">{total}</span>
                        </div>
                      </td>
                      <td className="tabular px-4 py-2.5 text-right font-semibold" style={{ color: scoreColor(a.score) }}>{a.score ?? '—'}</td>
                      <td className="tabular px-4 py-2.5 text-right text-muted">{a.total_requests}</td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-right">
                        <div className="text-muted">{fmtDate(a.created_at)}</div>
                        <div className="text-[11px] text-dim">{fmtDuration(a.started_at, a.finished_at)}</div>
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex justify-end gap-0.5">
                          <IconBtn title="Open console" onClick={() => nav(`/tester?id=${a.id}`)}><Terminal size={14} /></IconBtn>
                          <IconBtn title="View report" disabled={!done} onClick={() => nav(`/reports?id=${a.id}`)}><Eye size={14} /></IconBtn>
                          <IconLink title="Export PDF" href={api.reportPdfUrl(a.id)} disabled={!done}><FileDown size={14} /></IconLink>
                          <IconLink title="Export JSON" href={api.reportJsonUrl(a.id)} disabled={!done}><Braces size={14} /></IconLink>
                          <IconBtn title="Delete" danger disabled={!done} onClick={() => setToDelete(a)}><Trash2 size={14} /></IconBtn>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            <div className="border-t border-line px-4 py-2.5 text-xs text-dim">{list.data.total} assessment{list.data.total === 1 ? '' : 's'}</div>
          </div>
        )}
      </Card>

      <ConfirmDialog open={!!toDelete} busy={deleting} title="Delete assessment" onClose={() => setToDelete(null)} onConfirm={remove}
        message={<>Permanently delete <b className="text-ink">#{toDelete?.id} {toDelete?.name}</b> with its findings and console log? This cannot be undone.</>} />
    </>
  )
}

function IconBtn({ children, title, onClick, disabled, danger }: { children: React.ReactNode; title: string; onClick: () => void; disabled?: boolean; danger?: boolean }) {
  return (
    <button title={title} aria-label={title} disabled={disabled} onClick={onClick}
      className={cx('grid h-7 w-7 place-items-center rounded-md text-muted transition-colors disabled:opacity-30', danger ? 'hover:bg-critical/10 hover:text-critical' : 'hover:bg-white/5 hover:text-accent')}>
      {children}
    </button>
  )
}

function IconLink({ children, title, href, disabled }: { children: React.ReactNode; title: string; href: string; disabled?: boolean }) {
  if (disabled) return <span className="grid h-7 w-7 place-items-center text-muted opacity-30">{children}</span>
  return <a title={title} aria-label={title} href={href} download className="grid h-7 w-7 place-items-center rounded-md text-muted transition-colors hover:bg-white/5 hover:text-accent">{children}</a>
}
