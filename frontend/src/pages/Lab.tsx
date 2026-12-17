import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Copy, FlaskConical, GitCompare, KeyRound, Play, Plus, RotateCcw, Save, Send, ShieldCheck, ShieldOff, Trash2, UserRound,
} from 'lucide-react'
import { api } from '../lib/api'
import { useAsync } from '../lib/hooks'
import { MECHANISM_LABELS, scoreColor } from '../lib/format'
import type { LabConfig, PlaygroundResponse, Profile } from '../lib/types'
import { useToast } from '../components/Toast'
import {
  Badge, Button, Card, ConfirmDialog, Field, Modal, NumberInput, PageHeader, Spinner, Toggle, cx, inputCls,
} from '../components/ui'

type NumKey = { [K in keyof LabConfig]: LabConfig[K] extends number ? K : never }[keyof LabConfig]
type BoolKey = { [K in keyof LabConfig]: LabConfig[K] extends boolean ? K : never }[keyof LabConfig]

interface Group {
  title: string
  toggle?: BoolKey
  help: string
  bools?: { key: BoolKey; label: string; help: string }[]
  nums?: { key: NumKey; label: string; min: number; max: number; suffix?: string }[]
}

const GROUPS: Group[] = [
  { title: 'Rate limiting', toggle: 'rate_limit_enabled', help: 'Sliding-window request limit per client; returns HTTP 429 with Retry-After.',
    nums: [{ key: 'rate_limit_requests', label: 'Max requests', min: 1, max: 1000 }, { key: 'rate_limit_window_seconds', label: 'Window', min: 1, max: 3600, suffix: 'sec' }] },
  { title: 'Account lockout', toggle: 'lockout_enabled', help: 'Locks the account (HTTP 423) after consecutive failed logins.',
    nums: [{ key: 'lockout_threshold', label: 'Failure threshold', min: 1, max: 50 }, { key: 'lockout_duration_seconds', label: 'Lock duration', min: 1, max: 86400, suffix: 'sec' }] },
  { title: 'CAPTCHA simulation', toggle: 'captcha_enabled', help: 'Requires an arithmetic challenge after N failures. Unsolved attempts count as failures.',
    nums: [{ key: 'captcha_after_failures', label: 'Require after', min: 1, max: 50, suffix: 'fails' }] },
  { title: 'MFA simulation', toggle: 'mfa_enabled', help: 'MFA-enrolled accounts (carol.admin) must enter a one-time code from the simulated authenticator.' },
  { title: 'Login throttling', toggle: 'throttling_enabled', help: 'Exponential delay per account after each failed attempt.',
    nums: [{ key: 'throttle_base_delay_ms', label: 'Base delay', min: 0, max: 2000, suffix: 'ms' }, { key: 'throttle_max_delay_ms', label: 'Max delay', min: 0, max: 5000, suffix: 'ms' }] },
  { title: 'Authentication error handling', help: 'How the lab reports failures and malformed requests.',
    bools: [
      { key: 'generic_error_messages', label: 'Generic error messages', help: 'Same status and message for unknown user and wrong password' },
      { key: 'suppress_debug_errors', label: 'Suppress debug output', help: 'Malformed input returns 400 instead of a stack trace' },
      { key: 'constant_time_user_lookup', label: 'Constant-time user lookup', help: 'Hash a dummy password for unknown users' },
    ] },
  { title: 'Session management', help: 'Session cookie and lifecycle hardening.',
    bools: [
      { key: 'secure_cookies', label: 'Secure cookie flags', help: 'HttpOnly, Secure, SameSite=Strict' },
      { key: 'session_rotation', label: 'Random IDs + rotation on login', help: 'CSPRNG IDs; ignore client-supplied IDs' },
      { key: 'server_side_logout', label: 'Server-side logout', help: 'Invalidate the session on logout' },
      { key: 'security_headers', label: 'Security headers', help: 'CSP, XFO, HSTS, nosniff, Referrer-Policy, no-store' },
    ],
    nums: [{ key: 'session_ttl_minutes', label: 'Session lifetime', min: 1, max: 43200, suffix: 'min' }] },
]

const ALL_BOOLS: BoolKey[] = GROUPS.flatMap((g) => [...(g.toggle ? [g.toggle] : []), ...(g.bools?.map((b) => b.key) ?? [])])

type Tab = 'profiles' | 'compare' | 'playground'

export default function LabPage() {
  const [tab, setTab] = useState<Tab>('profiles')
  const profiles = useAsync(() => api.profiles())

  return (
    <>
      <PageHeader title="Security Lab" subtitle="Isolated in-process authentication laboratory with configurable protections and synthetic accounts" />
      <div className="mb-4 inline-flex rounded-lg border border-line bg-panel p-1">
        {([['profiles', 'Protection profiles', FlaskConical], ['compare', 'Compare', GitCompare], ['playground', 'Accounts & playground', KeyRound]] as const).map(([id, label, Icon]) => (
          <button key={id} onClick={() => setTab(id)}
            className={cx('inline-flex h-8 items-center gap-2 rounded-md px-3 text-[13px] transition-colors', tab === id ? 'bg-accent/10 text-accent' : 'text-muted hover:text-ink')}>
            <Icon size={14} />{label}
          </button>
        ))}
      </div>
      {profiles.loading && !profiles.data ? <Spinner /> : profiles.data && (
        tab === 'profiles' ? <ProfilesTab profiles={profiles.data} reload={() => profiles.reload(true)} />
          : tab === 'compare' ? <CompareTab profiles={profiles.data} />
            : <PlaygroundTab profiles={profiles.data} />
      )}
    </>
  )
}

function ProfilesTab({ profiles, reload }: { profiles: Profile[]; reload: () => Promise<void> }) {
  const toast = useToast()
  const nav = useNavigate()
  const [selId, setSelId] = useState(profiles[0]?.id)
  const sel = profiles.find((p) => p.id === selId) ?? profiles[0]
  const [draft, setDraft] = useState<LabConfig>(sel.config)
  const [meta, setMeta] = useState({ name: sel.name, description: sel.description })
  const [saving, setSaving] = useState(false)
  const [confirmDel, setConfirmDel] = useState(false)
  const [createOpen, setCreateOpen] = useState(false)
  const [newName, setNewName] = useState('')

  useEffect(() => { setDraft(sel.config); setMeta({ name: sel.name, description: sel.description }) }, [sel])
  const dirty = JSON.stringify(draft) !== JSON.stringify(sel.config) || meta.name !== sel.name || meta.description !== sel.description
  const invalid = Object.values(draft).some((v) => typeof v === 'number' && Number.isNaN(v))

  const set = <K extends keyof LabConfig>(k: K, v: LabConfig[K]) => setDraft((d) => ({ ...d, [k]: v }))

  const save = async () => {
    setSaving(true)
    try {
      await api.updateProfile(sel.id, { config: draft, ...(sel.is_builtin ? {} : meta) })
      await reload()
      toast('success', `Saved “${sel.name}”. Lab state for this profile was reset.`)
    } catch (e) { toast('error', e instanceof Error ? e.message : 'Save failed') } finally { setSaving(false) }
  }
  const restore = async () => {
    try { await api.restoreProfile(sel.id); await reload(); toast('success', 'Defaults restored') }
    catch (e) { toast('error', e instanceof Error ? e.message : 'Restore failed') }
  }
  const create = async () => {
    try {
      const p = await api.createProfile({ name: newName.trim(), base_profile_id: sel.id, description: `Custom profile based on ${sel.name}` })
      await reload(); setSelId(p.id); setCreateOpen(false); setNewName('')
      toast('success', `Created “${p.name}”`)
    } catch (e) { toast('error', e instanceof Error ? e.message : 'Create failed') }
  }
  const del = async () => {
    try { await api.deleteProfile(sel.id); setConfirmDel(false); setSelId(profiles[0].id); await reload(); toast('success', 'Profile deleted') }
    catch (e) { toast('error', e instanceof Error ? e.message : 'Delete failed') }
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[280px_minmax(0,1fr)]">
      <div className="space-y-2">
        {profiles.map((p) => {
          const on = Object.values(p.mechanisms).filter(Boolean).length
          return (
            <button key={p.id} onClick={() => setSelId(p.id)}
              className={cx('w-full rounded-xl border bg-panel p-3 text-left transition-colors', p.id === sel.id ? 'border-accent/60' : 'border-line hover:border-line-2')}>
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold">{p.name}</span>
                {p.is_builtin ? <Badge>built-in</Badge> : <Badge tone="accent">custom</Badge>}
              </div>
              <p className="mt-1 line-clamp-2 text-xs text-muted">{p.description}</p>
              <div className="mt-2 font-mono text-[11px] text-dim">/{p.slug} · {on}/{Object.keys(p.mechanisms).length} protections</div>
            </button>
          )
        })}
        <Button className="w-full" icon={<Plus size={15} />} onClick={() => setCreateOpen(true)}>New custom profile</Button>
      </div>

      <Card title={<span>{sel.name} <span className="ml-1 font-mono text-xs font-normal text-dim">/{sel.slug}</span></span>} icon={<FlaskConical size={15} />}
        actions={<div className="flex flex-wrap gap-2">
          <Button variant="ghost" icon={<ShieldCheck size={14} />} onClick={() => setDraft((d) => ({ ...d, ...Object.fromEntries(ALL_BOOLS.map((k) => [k, true])) }))}>Enable all</Button>
          <Button variant="ghost" icon={<ShieldOff size={14} />} onClick={() => setDraft((d) => ({ ...d, ...Object.fromEntries(ALL_BOOLS.map((k) => [k, false])) }))}>Disable all</Button>
        </div>}>
        {!sel.is_builtin && (
          <div className="mb-4 grid gap-3 md:grid-cols-2">
            <Field label="Name"><input className={inputCls} value={meta.name} maxLength={80} onChange={(e) => setMeta((m) => ({ ...m, name: e.target.value }))} /></Field>
            <Field label="Description"><input className={inputCls} value={meta.description} maxLength={400} onChange={(e) => setMeta((m) => ({ ...m, description: e.target.value }))} /></Field>
          </div>
        )}
        <div className="grid gap-3 xl:grid-cols-2">
          {GROUPS.map((g) => {
            const enabled = g.toggle ? draft[g.toggle] : true
            return (
              <div key={g.title} className={cx('rounded-lg border p-3.5 transition-colors', g.toggle && !enabled ? 'border-line bg-bg/30' : 'border-line-2 bg-panel-2/50')}>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="text-sm font-semibold">{g.title}</div>
                    <p className="mt-0.5 text-xs text-muted">{g.help}</p>
                  </div>
                  {g.toggle && <Toggle checked={draft[g.toggle]} onChange={(v) => set(g.toggle!, v)} label={g.title} />}
                </div>
                {g.bools && (
                  <div className="mt-3 space-y-2.5">
                    {g.bools.map((b) => (
                      <div key={b.key} className="flex items-center justify-between gap-3">
                        <div><div className="text-[13px]">{b.label}</div><div className="text-[11px] text-dim">{b.help}</div></div>
                        <Toggle checked={draft[b.key]} onChange={(v) => set(b.key, v)} label={b.label} />
                      </div>
                    ))}
                  </div>
                )}
                {g.nums && (
                  <div className="mt-3 grid grid-cols-2 gap-3">
                    {g.nums.map((n) => (
                      <Field key={n.key} label={n.label} hint={`${n.min}–${n.max}`}>
                        <NumberInput value={draft[n.key]} min={n.min} max={n.max} suffix={n.suffix} disabled={!enabled}
                          onChange={(v) => set(n.key, v)} />
                      </Field>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
          <Button variant="primary" icon={<Save size={15} />} disabled={!dirty || invalid} loading={saving} onClick={save}>Save changes</Button>
          <Button variant="ghost" disabled={!dirty} onClick={() => { setDraft(sel.config); setMeta({ name: sel.name, description: sel.description }) }}>Discard</Button>
          <Button variant="ghost" icon={<Play size={14} />} onClick={() => nav(`/tester?profile=${sel.id}`)}>Test this profile</Button>
          <div className="flex-1" />
          <Button variant="ghost" icon={<Copy size={14} />} onClick={() => { setNewName(`${sel.name} copy`); setCreateOpen(true) }}>Duplicate</Button>
          {sel.is_builtin
            ? <Button variant="secondary" icon={<RotateCcw size={14} />} onClick={restore}>Restore defaults</Button>
            : <Button variant="danger" icon={<Trash2 size={14} />} onClick={() => setConfirmDel(true)}>Delete</Button>}
        </div>
      </Card>

      <ConfirmDialog open={confirmDel} title="Delete profile" onClose={() => setConfirmDel(false)} onConfirm={del}
        message={<>Delete the custom profile <b className="text-ink">{sel.name}</b>? Past assessments keep a snapshot of its configuration.</>} />
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="New custom profile"
        footer={<><Button variant="ghost" onClick={() => setCreateOpen(false)}>Cancel</Button><Button variant="primary" disabled={!newName.trim()} onClick={create}>Create</Button></>}>
        <Field label="Profile name" hint={`Starts from the “${sel.name}” configuration.`}>
          <input autoFocus className={inputCls} value={newName} maxLength={80} onChange={(e) => setNewName(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && newName.trim() && create()} />
        </Field>
      </Modal>
    </div>
  )
}

const CONFIG_LABELS: Record<keyof LabConfig, string> = {
  rate_limit_enabled: 'Rate limiting', rate_limit_requests: '  max requests', rate_limit_window_seconds: '  window (s)',
  lockout_enabled: 'Account lockout', lockout_threshold: '  threshold', lockout_duration_seconds: '  duration (s)',
  captcha_enabled: 'CAPTCHA', captcha_after_failures: '  after failures', mfa_enabled: 'MFA',
  throttling_enabled: 'Throttling', throttle_base_delay_ms: '  base delay (ms)', throttle_max_delay_ms: '  max delay (ms)',
  generic_error_messages: 'Generic error messages', suppress_debug_errors: 'Suppress debug errors',
  constant_time_user_lookup: 'Constant-time lookup', secure_cookies: 'Secure cookies', security_headers: 'Security headers',
  session_rotation: 'Session rotation', server_side_logout: 'Server-side logout', session_ttl_minutes: 'Session TTL (min)',
}

function CompareTab({ profiles }: { profiles: Profile[] }) {
  const nav = useNavigate()
  const dash = useAsync(() => api.dashboard())
  const [a, setA] = useState(profiles.find((p) => p.slug === 'hardened')?.id ?? profiles[0].id)
  const [b, setB] = useState(profiles.find((p) => p.slug === 'vulnerable')?.id ?? profiles[profiles.length - 1].id)
  const pa = profiles.find((p) => p.id === a)!
  const pb = profiles.find((p) => p.id === b)!
  const score = (id: number) => dash.data?.profiles.find((p) => p.id === id)?.latest_score ?? null
  const diffs = useMemo(() => (Object.keys(CONFIG_LABELS) as (keyof LabConfig)[]).filter((k) => pa.config[k] !== pb.config[k]).length, [pa, pb])

  const cell = (v: boolean | number) => typeof v === 'boolean'
    ? <span className={v ? 'text-success' : 'text-critical'}>{v ? 'Enabled' : 'Disabled'}</span>
    : <span className="tabular font-mono">{v}</span>

  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2">
        {[{ id: a, set: setA, p: pa }, { id: b, set: setB, p: pb }].map(({ id, set, p }, i) => (
          <Card key={i}>
            <div className="flex items-center gap-3">
              <select className={cx(inputCls, 'flex-1')} value={id} onChange={(e) => set(Number(e.target.value))}>
                {profiles.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
              </select>
              <Button variant="ghost" icon={<Play size={14} />} onClick={() => nav(`/tester?profile=${p.id}`)}>Test</Button>
            </div>
            <div className="mt-3 flex items-end justify-between">
              <div className="text-xs text-muted">{p.description}</div>
              <div className="text-right">
                <div className="text-[10px] uppercase tracking-wider text-dim">Latest score</div>
                <div className="tabular text-2xl font-semibold" style={{ color: scoreColor(score(p.id)) }}>{score(p.id) ?? '—'}</div>
              </div>
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {Object.entries(p.mechanisms).map(([k, v]) => <Badge key={k} tone={v ? 'success' : 'critical'}>{MECHANISM_LABELS[k]}</Badge>)}
            </div>
          </Card>
        ))}
      </div>
      <Card title={`Configuration diff — ${diffs} difference${diffs === 1 ? '' : 's'}`} icon={<GitCompare size={15} />} bodyClass="p-0">
        <table className="w-full text-sm">
          <thead><tr className="border-b border-line text-left text-[11px] uppercase tracking-wider text-dim">
            <th className="px-4 py-2.5 font-medium">Setting</th><th className="px-4 py-2.5 font-medium">{pa.name}</th><th className="px-4 py-2.5 font-medium">{pb.name}</th>
          </tr></thead>
          <tbody>
            {(Object.keys(CONFIG_LABELS) as (keyof LabConfig)[]).map((k) => {
              const diff = pa.config[k] !== pb.config[k]
              return (
                <tr key={k} className={cx('border-b border-line/50 last:border-0', diff && 'bg-accent/[0.04]')}>
                  <td className={cx('whitespace-pre px-4 py-2', CONFIG_LABELS[k].startsWith('  ') ? 'text-muted' : 'font-medium')}>
                    {diff && <span className="mr-2 inline-block h-1.5 w-1.5 rounded-full bg-accent align-middle" />}{CONFIG_LABELS[k]}
                  </td>
                  <td className="px-4 py-2">{cell(pa.config[k])}</td>
                  <td className="px-4 py-2">{cell(pb.config[k])}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </Card>
    </div>
  )
}

function PlaygroundTab({ profiles }: { profiles: Profile[] }) {
  const toast = useToast()
  const accounts = useAsync(() => api.accounts())
  const [pid, setPid] = useState(profiles[0].id)
  const [username, setUsername] = useState('alice.test')
  const [password, setPassword] = useState('')
  const [captcha, setCaptcha] = useState<{ id: string; question: string } | null>(null)
  const [captchaAnswer, setCaptchaAnswer] = useState('')
  const [challenge, setChallenge] = useState('')
  const [code, setCode] = useState('')
  const [log, setLog] = useState<PlaygroundResponse[]>([])
  const [busy, setBusy] = useState<string | null>(null)

  const send = async (action: string, extra: Record<string, string | undefined> = {}) => {
    setBusy(action)
    try {
      const r = await api.playground(pid, { action, ...extra })
      setLog((l) => [r, ...l].slice(0, 30))
      const body = (r.body ?? {}) as Record<string, string>
      if (body.challenge_id) setChallenge(body.challenge_id)
      if (body.code) setCode(body.code)
      if (body.captcha_id) setCaptcha({ id: body.captcha_id, question: body.question })
      if (action === 'login' && captcha) { setCaptcha(null); setCaptchaAnswer('') }
    } catch (e) { toast('error', e instanceof Error ? e.message : 'Request failed') } finally { setBusy(null) }
  }

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[400px_minmax(0,1fr)]">
      <div className="space-y-4">
        <Card title="Synthetic accounts" icon={<UserRound size={15} />}>
          <div className="space-y-2">
            {accounts.data?.accounts.map((a) => (
              <button key={a.username} onClick={() => { setUsername(a.username); setPassword(a.password) }}
                className="flex w-full items-center gap-3 rounded-lg border border-line px-3 py-2 text-left transition-colors hover:border-accent/50">
                <div className="grid h-8 w-8 place-items-center rounded-full bg-accent/10 font-mono text-xs text-accent">{a.username[0].toUpperCase()}</div>
                <div className="min-w-0 flex-1">
                  <div className="font-mono text-[13px]">{a.username}</div>
                  <div className="font-mono text-[11px] text-dim">{a.password}</div>
                </div>
                <div className="flex gap-1">{a.role === 'admin' && <Badge tone="warning">admin</Badge>}{a.mfa_enrolled && <Badge tone="accent">MFA</Badge>}</div>
              </button>
            ))}
          </div>
          <p className="mt-3 text-[11px] text-dim">{accounts.data?.note} Failed-login checks use fixed values ({accounts.data?.fixed_wrong_password_pattern}).</p>
        </Card>

        <Card title="Manual login playground" icon={<KeyRound size={15} />}>
          <div className="space-y-3">
            <Field label="Lab profile">
              <select className={inputCls} value={pid} onChange={(e) => setPid(Number(e.target.value))}>
                {profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Username"><input className={inputCls} value={username} maxLength={128} onChange={(e) => setUsername(e.target.value)} /></Field>
              <Field label="Password"><input className={inputCls} type="password" value={password} maxLength={128} onChange={(e) => setPassword(e.target.value)} autoComplete="off" /></Field>
            </div>
            {captcha && (
              <Field label={`CAPTCHA (simulated): ${captcha.question}`}>
                <input className={inputCls} value={captchaAnswer} maxLength={16} onChange={(e) => setCaptchaAnswer(e.target.value)} placeholder="Answer" />
              </Field>
            )}
            <div className="flex flex-wrap gap-2">
              <Button variant="primary" icon={<Send size={14} />} loading={busy === 'login'} disabled={!username || !password}
                onClick={() => send('login', { username, password, ...(captcha ? { captcha_id: captcha.id, captcha_answer: captchaAnswer } : {}) })}>Sign in</Button>
              <Button loading={busy === 'captcha'} onClick={() => send('captcha', { username })}>Get CAPTCHA</Button>
              <Button loading={busy === 'me'} onClick={() => send('me')}>GET /me</Button>
              <Button loading={busy === 'logout'} onClick={() => send('logout')}>Logout</Button>
              <Button variant="ghost" loading={busy === 'login_page'} onClick={() => send('login_page')}>Login page</Button>
            </div>
            <div className="rounded-lg border border-line p-3">
              <div className="mb-2 text-xs font-medium text-muted">MFA (simulated authenticator)</div>
              <div className="grid grid-cols-[1fr_110px] gap-2">
                <input className={cx(inputCls, 'font-mono text-xs')} value={challenge} placeholder="challenge id" onChange={(e) => setChallenge(e.target.value.replace(/[^A-Za-z0-9_-]/g, ''))} />
                <input className={cx(inputCls, 'font-mono')} value={code} placeholder="code" maxLength={6} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} />
              </div>
              <div className="mt-2 flex gap-2">
                <Button disabled={!challenge} loading={busy === 'mfa_simulator'} onClick={() => send('mfa_simulator', { challenge_id: challenge })}>Get code</Button>
                <Button disabled={!challenge || !code} loading={busy === 'mfa_verify'} onClick={() => send('mfa_verify', { challenge_id: challenge, code })}>Verify</Button>
              </div>
            </div>
            <Button variant="ghost" icon={<RotateCcw size={14} />} onClick={async () => { await api.resetLabState(); setLog([]); setCaptcha(null); setChallenge(''); setCode(''); toast('success', 'Lab state reset (counters, lockouts, sessions)') }}>
              Reset lab state
            </Button>
          </div>
        </Card>
      </div>

      <Card title="Lab responses" icon={<Send size={15} />} actions={log.length > 0 && <button className="text-xs text-muted hover:text-ink" onClick={() => setLog([])}>Clear</button>}>
        {log.length === 0 ? <p className="py-8 text-center text-sm text-muted">Send a request to see the raw lab response, including status, timing, headers and cookies.</p> : (
          <div className="space-y-3">
            {log.map((r, i) => (
              <div key={log.length - i} className="animate-slide-up overflow-hidden rounded-lg border border-line">
                <div className="flex flex-wrap items-center gap-3 border-b border-line bg-panel-2 px-3 py-2 font-mono text-xs">
                  <span className={cx('font-semibold', r.status_code < 300 ? 'text-success' : r.status_code < 500 ? 'text-warning' : 'text-critical')}>{r.status_code}</span>
                  <span className="flex-1 text-ink">{r.request}</span>
                  <span className="text-dim">{r.elapsed_ms.toFixed(1)} ms</span>
                </div>
                <div className="grid gap-0 md:grid-cols-2">
                  <pre className="max-h-64 overflow-auto border-b border-line bg-[#070A12] p-3 font-mono text-[11.5px] leading-relaxed text-[#C7D2E3] md:border-b-0 md:border-r">
                    {typeof r.body === 'string' ? r.body : JSON.stringify(r.body, null, 2)}
                  </pre>
                  <pre className="max-h-64 overflow-auto bg-[#070A12] p-3 font-mono text-[11px] leading-relaxed text-dim">
                    {Object.entries(r.headers).map(([k, v]) => `${k}: ${v}`).join('\n')}
                    {r.session_cookie && <span className="text-accent">{`\nset-cookie: ${r.session_cookie}`}</span>}
                  </pre>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  )
}
