import { useEffect, useState } from 'react'
import { AlertOctagon, Lock, RotateCcw, Save, ShieldCheck, SlidersHorizontal, Trash2 } from 'lucide-react'
import { api } from '../lib/api'
import { useAsync } from '../lib/hooks'
import type { RunSettings } from '../lib/types'
import { useToast } from '../components/Toast'
import { Button, Card, ConfirmDialog, Field, NumberInput, PageHeader, Spinner } from '../components/ui'

export default function SettingsPage() {
  const toast = useToast()
  const settings = useAsync(() => api.settings())
  const limits = useAsync(() => api.limits())
  const [draft, setDraft] = useState<RunSettings | null>(null)
  const [saving, setSaving] = useState(false)
  const [confirmClear, setConfirmClear] = useState(false)

  useEffect(() => { if (settings.data) setDraft(settings.data) }, [settings.data])
  if (!draft || !limits.data) return <Spinner />
  const L = limits.data
  const dirty = JSON.stringify(draft) !== JSON.stringify(settings.data)
  const invalid = Object.values(draft).some((v) => Number.isNaN(v))
  const set = (k: keyof RunSettings) => (v: number) => setDraft((d) => d && ({ ...d, [k]: v }))

  const save = async () => {
    setSaving(true)
    try { settings.setData(await api.saveSettings(draft)); toast('success', 'Settings saved') }
    catch (e) { toast('error', e instanceof Error ? e.message : 'Save failed') } finally { setSaving(false) }
  }

  const fields: { k: keyof RunSettings; label: string; min: number; max: number; hint: string; suffix?: string }[] = [
    { k: 'failed_login_attempts', label: 'Failed-login attempts', min: 1, max: L.max_attempts_per_check, hint: 'Failed Login Handling check' },
    { k: 'lockout_attempts', label: 'Lockout verification attempts', min: 1, max: L.max_attempts_per_check, hint: 'Should exceed the lockout threshold' },
    { k: 'rate_limit_burst', label: 'Rate-limit burst size', min: 1, max: L.max_attempts_per_check, hint: 'Requests sent to look for HTTP 429' },
    { k: 'timing_samples', label: 'Timing samples per group', min: 2, max: L.max_timing_samples, hint: 'Response Time Analysis' },
    { k: 'request_interval_ms', label: 'Delay between requests', min: 0, max: L.max_request_interval_ms, hint: 'Slows runs down to observe them', suffix: 'ms' },
    { k: 'max_requests_per_run', label: 'Request budget per run', min: 20, max: L.max_requests_per_run, hint: 'Run stops when reached' },
  ]

  return (
    <>
      <PageHeader title="Settings" subtitle="Test-run bounds and maintenance" />
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Test run limits" icon={<SlidersHorizontal size={15} />}>
          <div className="grid gap-4 sm:grid-cols-2">
            {fields.map((f) => (
              <Field key={f.k} label={f.label} hint={<>{f.hint} · allowed {f.min}–{f.max}</>}>
                <NumberInput value={draft[f.k]} min={f.min} max={f.max} suffix={f.suffix} onChange={set(f.k)} />
              </Field>
            ))}
          </div>
          <div className="mt-5 flex gap-2 border-t border-line pt-4">
            <Button variant="primary" icon={<Save size={15} />} disabled={!dirty || invalid} loading={saving} onClick={save}>Save settings</Button>
            <Button variant="ghost" icon={<RotateCcw size={14} />} onClick={async () => { settings.setData(await api.resetSettings()); toast('success', 'Defaults restored') }}>Restore defaults</Button>
          </div>
        </Card>

        <Card title="Safety guarantees" icon={<ShieldCheck size={15} />}>
          <ul className="space-y-3 text-sm text-muted">
            {[
              'Tests can only target the built-in lab. It runs in-process and has no network listener, so the vulnerable profiles are never exposed.',
              'No URL or host input exists anywhere, and the engine rejects every target except the internal lab address (SSRF protection).',
              'Only fixed synthetic credentials and fixed wrong passwords are used. No wordlists, no password discovery.',
              `Hard caps enforced server-side: ${L.max_attempts_per_check} attempts per check, ${L.max_requests_per_run} requests per run, one run at a time.`,
              'Passwords are redacted from logs, console events and reports.',
            ].map((t) => <li key={t} className="flex gap-2.5"><Lock size={14} className="mt-0.5 shrink-0 text-accent" />{t}</li>)}
          </ul>
        </Card>

        <Card className="xl:col-span-3" title="Maintenance" icon={<AlertOctagon size={15} />}>
          <div className="flex flex-wrap items-center gap-3">
            <Button icon={<RotateCcw size={14} />} onClick={async () => { const r = await api.resetLabState(); toast('success', `Lab state reset (${r.cleared_namespaces} namespaces cleared)`) }}>
              Reset lab state
            </Button>
            <span className="text-xs text-muted">Clears rate-limit counters, lockouts, sessions and challenges.</span>
            <div className="flex-1" />
            <Button variant="danger" icon={<Trash2 size={14} />} onClick={() => setConfirmClear(true)}>Delete all test history</Button>
          </div>
        </Card>
      </div>
      <ConfirmDialog open={confirmClear} title="Delete all history" confirmLabel="Delete everything" onClose={() => setConfirmClear(false)}
        onConfirm={async () => {
          try { const r = await api.deleteAllAssessments(); toast('success', `Deleted ${r.deleted} assessments`) }
          catch (e) { toast('error', e instanceof Error ? e.message : 'Failed') }
          setConfirmClear(false)
        }}
        message="This permanently deletes every stored assessment, finding and console log. This cannot be undone." />
    </>
  )
}
