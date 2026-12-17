import { useEffect, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { Loader2, X } from 'lucide-react'
import { SEVERITY_COLOR } from '../lib/format'
import type { Severity } from '../lib/types'

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(' ')
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight text-ink">{title}</h1>
        {subtitle && <p className="mt-0.5 text-sm text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Card({ title, icon, actions, children, className, bodyClass }: {
  title?: ReactNode; icon?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; bodyClass?: string
}) {
  return (
    <section className={cx('animate-slide-up rounded-xl border border-line bg-panel', className)}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
          <h2 className="flex items-center gap-2 text-[13px] font-semibold tracking-wide text-ink">
            {icon && <span className="text-accent">{icon}</span>}
            {title}
          </h2>
          {actions}
        </header>
      )}
      <div className={cx('p-4', bodyClass)}>{children}</div>
    </section>
  )
}

export function StatCard({ label, value, hint, icon, tone = 'accent' }: {
  label: string; value: ReactNode; hint?: ReactNode; icon: ReactNode; tone?: 'accent' | 'success' | 'warning' | 'critical'
}) {
  const color = { accent: 'text-accent bg-accent/10', success: 'text-success bg-success/10',
    warning: 'text-warning bg-warning/10', critical: 'text-critical bg-critical/10' }[tone]
  return (
    <div className="animate-slide-up rounded-xl border border-line bg-panel p-4">
      <div className="flex items-start justify-between">
        <span className="text-xs font-medium uppercase tracking-wider text-muted">{label}</span>
        <span className={cx('grid h-8 w-8 place-items-center rounded-lg', color)}>{icon}</span>
      </div>
      <div className="tabular mt-2 text-[28px] font-semibold leading-none tracking-tight">{value}</div>
      {hint && <div className="mt-2 text-xs text-muted">{hint}</div>}
    </div>
  )
}

type Tone = 'success' | 'warning' | 'critical' | 'accent' | 'muted' | 'low'
const TONE: Record<Tone, string> = {
  success: 'bg-success/12 text-success ring-success/25',
  warning: 'bg-warning/12 text-warning ring-warning/25',
  critical: 'bg-critical/12 text-critical ring-critical/25',
  accent: 'bg-accent/10 text-accent ring-accent/25',
  muted: 'bg-white/5 text-muted ring-white/10',
  low: 'bg-low/12 text-low ring-low/25',
}

export function Badge({ tone = 'muted', children, dot, pulse }: { tone?: Tone; children: ReactNode; dot?: boolean; pulse?: boolean }) {
  return (
    <span className={cx('inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ring-1 ring-inset', TONE[tone])}>
      {dot && <span className={cx('h-1.5 w-1.5 rounded-full bg-current', pulse && 'animate-pulse')} />}
      {children}
    </span>
  )
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  const c = SEVERITY_COLOR[severity]
  return (
    <span className="inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ring-1 ring-inset"
      style={{ color: c, backgroundColor: `${c}1F`, boxShadow: `inset 0 0 0 1px ${c}40` }}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: c }} />
      {severity}
    </span>
  )
}

type BtnVariant = 'primary' | 'secondary' | 'ghost' | 'danger'
export function Button({ variant = 'secondary', loading, icon, children, className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: BtnVariant; loading?: boolean; icon?: ReactNode
}) {
  const v = {
    primary: 'bg-accent text-[#04121A] hover:bg-[#5CF0FF] font-semibold',
    secondary: 'bg-panel-2 text-ink ring-1 ring-inset ring-line-2 hover:bg-line',
    ghost: 'text-muted hover:text-ink hover:bg-white/5',
    danger: 'bg-critical/10 text-critical ring-1 ring-inset ring-critical/30 hover:bg-critical/20',
  }[variant]
  return (
    <button {...rest} disabled={rest.disabled || loading}
      className={cx('inline-flex h-9 items-center justify-center gap-2 rounded-lg px-3.5 text-sm transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-45', v, className)}>
      {loading ? <Loader2 size={15} className="animate-spin" /> : icon}
      {children}
    </button>
  )
}

export function LinkButton({ href, icon, children, download }: { href: string; icon?: ReactNode; children: ReactNode; download?: boolean }) {
  return (
    <a href={href} download={download}
      className="inline-flex h-9 items-center gap-2 rounded-lg bg-panel-2 px-3.5 text-sm text-ink ring-1 ring-inset ring-line-2 transition-colors hover:bg-line">
      {icon}{children}
    </a>
  )
}

export function Toggle({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label?: string; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cx('relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors duration-200 disabled:opacity-40',
        checked ? 'bg-accent' : 'bg-line-2')}>
      <span className={cx('inline-block h-4 w-4 rounded-full bg-white shadow transition-transform duration-200',
        checked ? 'translate-x-[18px]' : 'translate-x-0.5')} />
    </button>
  )
}

export const inputCls =
  'h-9 w-full rounded-lg border border-line-2 bg-bg px-3 text-sm text-ink placeholder:text-dim transition-colors focus:border-accent/60 focus:outline-none'

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-medium text-muted">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[11px] text-dim">{hint}</span>}
    </label>
  )
}

export function NumberInput({ value, onChange, min, max, step = 1, disabled, suffix }: {
  value: number; onChange: (v: number) => void; min: number; max: number; step?: number; disabled?: boolean; suffix?: string
}) {
  return (
    <div className="relative">
      <input type="number" value={Number.isNaN(value) ? '' : value} min={min} max={max} step={step} disabled={disabled}
        onChange={(e) => onChange(e.target.value === '' ? NaN : Number(e.target.value))}
        className={cx(inputCls, 'tabular pr-12 disabled:opacity-40')} />
      {suffix && <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs text-dim">{suffix}</span>}
    </div>
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-10 text-sm text-muted">
      <Loader2 size={16} className="animate-spin text-accent" /> {label ?? 'Loading…'}
    </div>
  )
}

export function EmptyState({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 grid h-11 w-11 place-items-center rounded-xl bg-accent/10 text-accent">{icon}</div>
      <div className="text-sm font-semibold">{title}</div>
      {children && <div className="mt-1 max-w-sm text-sm text-muted">{children}</div>}
    </div>
  )
}

export function Modal({ open, onClose, title, children, footer }: {
  open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode
}) {
  useEffect(() => {
    if (!open) return
    const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 grid animate-fade-in place-items-center bg-black/60 p-4 backdrop-blur-[2px]" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" className="w-full max-w-md animate-slide-up rounded-xl border border-line-2 bg-panel shadow-2xl" onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
          <h3 className="text-sm font-semibold">{title}</h3>
          <button onClick={onClose} className="text-muted hover:text-ink" aria-label="Close"><X size={16} /></button>
        </div>
        <div className="px-5 py-4 text-sm text-muted">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-line px-5 py-3">{footer}</div>}
      </div>
    </div>
  )
}

export function ConfirmDialog({ open, title, message, confirmLabel = 'Delete', onConfirm, onClose, busy }: {
  open: boolean; title: string; message: ReactNode; confirmLabel?: string; onConfirm: () => void; onClose: () => void; busy?: boolean
}) {
  return (
    <Modal open={open} onClose={onClose} title={title}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="danger" loading={busy} onClick={onConfirm}>{confirmLabel}</Button></>}>
      {message}
    </Modal>
  )
}

export function ProgressBar({ value, tone = 'accent' }: { value: number; tone?: 'accent' | 'success' | 'warning' | 'critical' }) {
  const bg = { accent: 'bg-accent', success: 'bg-success', warning: 'bg-warning', critical: 'bg-critical' }[tone]
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-line">
      <div className={cx('h-full rounded-full transition-[width] duration-500 ease-out', bg)} style={{ width: `${Math.max(0, Math.min(100, value * 100))}%` }} />
    </div>
  )
}

export function ScoreRing({ score, size = 112 }: { score: number | null; size?: number }) {
  const r = size / 2 - 8
  const c = 2 * Math.PI * r
  const pct = score === null ? 0 : score / 100
  const color = score === null ? '#5B6880' : score >= 80 ? '#22C55E' : score >= 50 ? '#F59E0B' : '#EF4444'
  return (
    <div className="relative" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#1F2A3D" strokeWidth={8} fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth={8} fill="none" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - pct)} style={{ transition: 'stroke-dashoffset 0.8s ease-out' }} />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div>
          <div className="tabular text-2xl font-semibold leading-none" style={{ color }}>{score ?? '—'}</div>
          <div className="mt-1 text-[10px] uppercase tracking-widest text-dim">/ 100</div>
        </div>
      </div>
    </div>
  )
}
