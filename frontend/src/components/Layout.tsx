import { Suspense, useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  Bug, FileText, FlaskConical, History, LayoutDashboard, Menu, Settings, ShieldCheck, Terminal, X,
} from 'lucide-react'
import { api } from '../lib/api'
import { Spinner, cx } from './ui'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/tester', label: 'Authentication Tester', icon: Terminal },
  { to: '/lab', label: 'Security Lab', icon: FlaskConical },
  { to: '/vulnerabilities', label: 'Vulnerabilities', icon: Bug },
  { to: '/reports', label: 'Reports', icon: FileText },
  { to: '/history', label: 'Test History', icon: History },
  { to: '/settings', label: 'Settings', icon: Settings },
]

function Logo() {
  return (
    <div className="flex items-center gap-2.5">
      <div className="grid h-8 w-8 place-items-center rounded-lg bg-accent/10 ring-1 ring-inset ring-accent/30">
        <ShieldCheck size={17} className="text-accent" />
      </div>
      <div className="leading-tight">
        <div className="text-[14px] font-semibold tracking-tight">CyberAuth</div>
        <div className="font-mono text-[10px] uppercase tracking-[0.18em] text-dim">Tester</div>
      </div>
    </div>
  )
}

export function Layout() {
  const [open, setOpen] = useState(false)
  const [online, setOnline] = useState<boolean | null>(null)
  const [version, setVersion] = useState('')
  const loc = useLocation()

  useEffect(() => setOpen(false), [loc.pathname])
  useEffect(() => {
    let stop = false
    const ping = () => api.health().then((h) => { if (!stop) { setOnline(true); setVersion(h.version) } }).catch(() => !stop && setOnline(false))
    ping()
    const t = setInterval(ping, 15000)
    return () => { stop = true; clearInterval(t) }
  }, [])

  const sidebar = (
    <nav className="flex h-full flex-col">
      <div className="flex h-16 items-center px-5"><Logo /></div>
      <div className="px-3 pb-2 pt-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-dim">Navigation</div>
      <ul className="flex-1 space-y-0.5 px-3">
        {NAV.map(({ to, label, icon: Icon }) => (
          <li key={to}>
            <NavLink to={to} end={to === '/'}
              className={({ isActive }) => cx(
                'group relative flex h-9 items-center gap-3 rounded-lg px-3 text-[13px] transition-colors duration-150',
                isActive ? 'bg-accent/10 text-accent' : 'text-muted hover:bg-white/[0.04] hover:text-ink')}>
              {({ isActive }) => (<>
                {isActive && <span className="absolute -left-3 h-5 w-[3px] rounded-r bg-accent" />}
                <Icon size={16} strokeWidth={isActive ? 2.2 : 1.8} />
                {label}
              </>)}
            </NavLink>
          </li>
        ))}
      </ul>
      <div className="m-3 rounded-lg border border-line bg-bg/60 p-3">
        <div className="flex items-center gap-2 text-xs">
          <span className={cx('h-2 w-2 rounded-full', online === null ? 'bg-dim' : online ? 'bg-success' : 'bg-critical')} />
          <span className="text-muted">{online === null ? 'Connecting…' : online ? 'Backend online' : 'Backend offline'}</span>
        </div>
        <div className="mt-1.5 font-mono text-[10px] text-dim">Local lab only · v{version || '—'}</div>
      </div>
    </nav>
  )

  return (
    <div className="flex h-full">
      <aside className="hidden w-60 shrink-0 border-r border-line bg-panel lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 animate-fade-in bg-black/60" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 animate-slide-up border-r border-line bg-panel">
            <button className="absolute right-3 top-5 text-muted" onClick={() => setOpen(false)} aria-label="Close menu"><X size={18} /></button>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center gap-3 border-b border-line bg-panel px-4 lg:hidden">
          <button onClick={() => setOpen(true)} className="text-muted" aria-label="Open menu"><Menu size={20} /></button>
          <Logo />
        </header>
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6 lg:px-8">
            <Suspense fallback={<Spinner />}><Outlet /></Suspense>
          </div>
        </main>
      </div>
    </div>
  )
}
