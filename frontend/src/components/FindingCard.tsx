import { useState } from 'react'
import { ChevronDown, ExternalLink } from 'lucide-react'
import { SEVERITY_COLOR } from '../lib/format'
import type { Finding } from '../lib/types'
import { SeverityBadge, cx } from './ui'

export function FindingCard({ finding, meta, defaultOpen = false }: {
  finding: Pick<Finding, 'name' | 'severity' | 'cwe' | 'owasp' | 'description' | 'impact' | 'remediation' | 'evidence'> & { id?: number | string }
  meta?: React.ReactNode
  defaultOpen?: boolean
}) {
  const [open, setOpen] = useState(defaultOpen)
  const cweNum = finding.cwe.split('-')[1]
  return (
    <div className="overflow-hidden rounded-lg border border-line bg-panel-2/60 transition-colors hover:border-line-2"
      style={{ boxShadow: `inset 3px 0 0 ${SEVERITY_COLOR[finding.severity]}` }}>
      <button onClick={() => setOpen((v) => !v)} className="flex w-full items-center gap-3 px-4 py-3 text-left" aria-expanded={open}>
        <SeverityBadge severity={finding.severity} />
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{finding.name}</div>
          <div className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-muted">
            <span className="font-mono">{finding.cwe}</span>
            <span className="truncate">{finding.owasp}</span>
            {meta}
          </div>
        </div>
        <ChevronDown size={16} className={cx('shrink-0 text-dim transition-transform duration-200', open && 'rotate-180')} />
      </button>
      {open && (
        <div className="grid animate-fade-in gap-4 border-t border-line px-4 py-4 text-sm md:grid-cols-2">
          <Section title="Technical description">{finding.description}</Section>
          <Section title="Security impact">{finding.impact}</Section>
          <div className="md:col-span-2">
            <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-dim">Test evidence</div>
            <pre className="overflow-x-auto rounded-md border border-line bg-[#070A12] p-3 font-mono text-[12px] leading-relaxed text-[#C7D2E3]">
              {finding.evidence.map((e) => `› ${e}`).join('\n')}
            </pre>
          </div>
          <div className="md:col-span-2 rounded-md border border-success/20 bg-success/5 p-3">
            <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-success">Remediation</div>
            <p className="text-[#C7D2E3]">{finding.remediation}</p>
          </div>
          <div className="md:col-span-2 flex gap-4 text-xs">
            <a className="inline-flex items-center gap-1 text-accent hover:underline" target="_blank" rel="noreferrer noopener"
              href={`https://cwe.mitre.org/data/definitions/${cweNum}.html`}>{finding.cwe} on MITRE <ExternalLink size={11} /></a>
            <a className="inline-flex items-center gap-1 text-accent hover:underline" target="_blank" rel="noreferrer noopener"
              href={owaspUrl(finding.owasp)}>{finding.owasp.slice(0, 8)} on OWASP <ExternalLink size={11} /></a>
          </div>
        </div>
      )}
    </div>
  )
}

const OWASP_PAGES: Record<string, string> = {
  A04: 'A04_2021-Insecure_Design',
  A05: 'A05_2021-Security_Misconfiguration',
  A07: 'A07_2021-Identification_and_Authentication_Failures',
}

function owaspUrl(ref: string) {
  const page = OWASP_PAGES[ref.slice(0, 3)]
  return page ? `https://owasp.org/Top10/${page}/` : 'https://owasp.org/Top10/'
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-dim">{title}</div>
      <p className="leading-relaxed text-[#C7D2E3]">{children}</p>
    </div>
  )
}
