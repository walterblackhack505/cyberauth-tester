import type { CheckStatus, RunStatus, Severity } from './types'

export const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low', 'info']

export const SEVERITY_COLOR: Record<Severity, string> = {
  critical: '#EF4444',
  high: '#F97316',
  medium: '#F59E0B',
  low: '#38BDF8',
  info: '#8A97AD',
}

export const MECHANISM_LABELS: Record<string, string> = {
  rate_limiting: 'Rate limiting',
  account_lockout: 'Account lockout',
  captcha: 'CAPTCHA',
  mfa: 'MFA',
  throttling: 'Throttling',
  error_handling: 'Error handling',
  session_hardening: 'Session hardening',
  security_headers: 'Security headers',
}

export function scoreColor(score: number | null | undefined): string {
  if (score === null || score === undefined) return '#5B6880'
  if (score >= 80) return '#22C55E'
  if (score >= 50) return '#F59E0B'
  return '#EF4444'
}

export function scoreRating(score: number | null | undefined): string {
  if (score === null || score === undefined) return 'No data'
  if (score >= 90) return 'Strong'
  if (score >= 70) return 'Moderate'
  if (score >= 40) return 'Weak'
  return 'Critical'
}

export function runStatusTone(s: RunStatus): 'success' | 'warning' | 'critical' | 'accent' | 'muted' {
  return ({ completed: 'success', stopped: 'warning', failed: 'critical', running: 'accent', queued: 'muted' } as const)[s]
}

export function checkStatusTone(s: CheckStatus): 'success' | 'warning' | 'critical' | 'muted' {
  return ({ passed: 'success', failed: 'critical', warning: 'warning', error: 'critical', skipped: 'muted' } as const)[s]
}

export function sortBySeverity<T extends { severity: Severity }>(items: T[]): T[] {
  return [...items].sort((a, b) => SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity))
}

export function totalFindings(counts: Partial<Record<Severity, number>>): number {
  return Object.values(counts).reduce((a, b) => a + (b ?? 0), 0)
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString(undefined, { year: 'numeric', month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

export function fmtTime(iso: string): string {
  const d = new Date(iso)
  return d.toLocaleTimeString(undefined, { hour12: false }) + '.' + String(d.getMilliseconds()).padStart(3, '0')
}

export function fmtDuration(start: string | null, end: string | null): string {
  if (!start || !end) return '—'
  const s = (new Date(end).getTime() - new Date(start).getTime()) / 1000
  return s < 60 ? `${s.toFixed(1)}s` : `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`
}

export function relTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const diff = (Date.now() - new Date(iso).getTime()) / 1000
  if (diff < 60) return 'just now'
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`
  return `${Math.floor(diff / 86400)}d ago`
}
