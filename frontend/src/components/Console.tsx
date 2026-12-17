import { useEffect, useRef, useState } from 'react'
import { ArrowDownToLine, Trash2 } from 'lucide-react'
import type { TestEvent } from '../lib/types'
import { fmtTime } from '../lib/format'
import { cx } from './ui'

const LEVEL_COLOR: Record<TestEvent['level'], string> = {
  info: 'text-[#9FB0C8]',
  success: 'text-success',
  warning: 'text-warning',
  critical: 'text-critical',
}

function statusColor(code: number | null) {
  if (!code) return 'text-dim'
  if (code < 300) return 'text-success'
  if (code === 429 || code === 423) return 'text-accent'
  if (code < 500) return 'text-warning'
  return 'text-critical'
}

export function Console({ events, running, onClear, height = 'h-[460px]' }: {
  events: TestEvent[]; running: boolean; onClear?: () => void; height?: string
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [follow, setFollow] = useState(true)
  const [filter, setFilter] = useState<'all' | 'requests' | 'protection' | 'results'>('all')

  useEffect(() => {
    if (follow && ref.current) ref.current.scrollTop = ref.current.scrollHeight
  }, [events, follow])

  const shown = events.filter((e) =>
    filter === 'all' ? true : filter === 'requests' ? e.kind === 'request'
      : filter === 'protection' ? e.kind === 'protection' : e.kind === 'result' || e.kind === 'error')

  return (
    <div className="overflow-hidden rounded-xl border border-line bg-[#070A12]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-panel px-3 py-2">
        <div className="flex items-center gap-2">
          <span className="flex gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-critical/70" /><span className="h-2.5 w-2.5 rounded-full bg-warning/70" /><span className="h-2.5 w-2.5 rounded-full bg-success/70" />
          </span>
          <span className="ml-2 font-mono text-xs text-muted">cyberauth@lab:~$ live-console</span>
          {running && <span className="ml-1 inline-flex items-center gap-1.5 font-mono text-[11px] text-accent"><span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent" />streaming</span>}
        </div>
        <div className="flex items-center gap-1">
          {(['all', 'requests', 'protection', 'results'] as const).map((f) => (
            <button key={f} onClick={() => setFilter(f)}
              className={cx('rounded px-2 py-1 font-mono text-[11px] capitalize transition-colors', filter === f ? 'bg-accent/15 text-accent' : 'text-dim hover:text-ink')}>{f}</button>
          ))}
          <button onClick={() => setFollow((v) => !v)} title="Auto-scroll"
            className={cx('ml-1 rounded p-1.5 transition-colors', follow ? 'text-accent' : 'text-dim hover:text-ink')}><ArrowDownToLine size={13} /></button>
          {onClear && <button onClick={onClear} title="Clear console" className="rounded p-1.5 text-dim hover:text-ink"><Trash2 size={13} /></button>}
        </div>
      </div>
      <div ref={ref} onScroll={(e) => {
        const el = e.currentTarget
        setFollow(el.scrollHeight - el.scrollTop - el.clientHeight < 24)
      }} className={cx('overflow-y-auto px-3 py-2 font-mono text-[12px] leading-[1.7]', height)}>
        {shown.length === 0 && (
          <div className="text-dim">
            <span className="text-accent">$</span> waiting for test run…{running ? '' : ' select a profile and checks, then press Start.'}
            <span className="ml-1 inline-block h-3.5 w-1.5 translate-y-0.5 animate-pulse bg-accent/70" />
          </div>
        )}
        {shown.map((e) => (
          <div key={e.seq} className="flex gap-3 whitespace-pre-wrap break-all hover:bg-white/[0.02]">
            <span className="shrink-0 text-dim">{fmtTime(e.ts)}</span>
            {e.kind === 'request' ? (
              <>
                <span className={cx('w-9 shrink-0 text-right tabular font-semibold', statusColor(e.status_code))}>{e.status_code}</span>
                <span className="w-16 shrink-0 text-right tabular text-dim">{e.elapsed_ms?.toFixed(1)}ms</span>
                <span className="text-[#C7D2E3]">{e.message}</span>
              </>
            ) : e.kind === 'protection' ? (
              <span className="text-accent">  ◆ PROTECTION  {e.message}</span>
            ) : e.kind === 'result' ? (
              <span className={cx('font-semibold', LEVEL_COLOR[e.level])}>{e.level === 'success' ? '✔' : e.level === 'critical' ? '✖' : '▲'} {e.message}</span>
            ) : (
              <span className={cx(LEVEL_COLOR[e.level], e.kind === 'info' && e.message.startsWith('[') && 'font-semibold text-ink')}>{e.kind === 'error' ? '! ' : '» '}{e.message}</span>
            )}
          </div>
        ))}
        {running && shown.length > 0 && <span className="inline-block h-3.5 w-1.5 animate-pulse bg-accent/70" />}
      </div>
    </div>
  )
}
