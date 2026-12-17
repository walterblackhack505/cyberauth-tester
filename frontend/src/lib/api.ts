import type {
  AssessmentDetail, AssessmentSummary, CheckInfo, Dashboard, EventPage, FindingWithAssessment, HardLimits,
  LabConfig, PlaygroundResponse, Profile, Report, RunSettings, Severity, SyntheticAccount,
} from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

function describe(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: (string | number)[]; msg?: string }) =>
        `${(d.loc ?? []).filter((x) => x !== 'body').join('.')}: ${d.msg ?? 'invalid'}`)
      .join('; ')
  }
  return 'Request failed'
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`
    try { msg = describe((await res.json()).detail) } catch { /* not JSON */ }
    throw new ApiError(res.status, msg)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

const q = (params: Record<string, string | number | boolean | undefined | null>) => {
  const s = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') s.set(k, String(v)) })
  const str = s.toString()
  return str ? `?${str}` : ''
}

export const api = {
  health: () => request<{ status: string; version: string }>('GET', '/api/health'),
  dashboard: () => request<Dashboard>('GET', '/api/dashboard'),
  checks: () => request<CheckInfo[]>('GET', '/api/checks'),

  profiles: () => request<Profile[]>('GET', '/api/lab/profiles'),
  createProfile: (body: { name: string; description?: string; base_profile_id?: number }) =>
    request<Profile>('POST', '/api/lab/profiles', body),
  updateProfile: (id: number, body: { name?: string; description?: string; config?: LabConfig }) =>
    request<Profile>('PUT', `/api/lab/profiles/${id}`, body),
  restoreProfile: (id: number) => request<Profile>('POST', `/api/lab/profiles/${id}/restore-defaults`),
  deleteProfile: (id: number) => request<void>('DELETE', `/api/lab/profiles/${id}`),
  resetLabState: () => request<{ cleared_namespaces: number }>('POST', '/api/lab/reset-state'),
  accounts: () => request<{ accounts: SyntheticAccount[]; fixed_wrong_password_pattern: string; note: string }>('GET', '/api/lab/accounts'),
  playground: (id: number, body: Record<string, string | undefined>) =>
    request<PlaygroundResponse>('POST', `/api/lab/profiles/${id}/playground`, body),

  startAssessment: (body: { profile_id: number; checks: string[]; name?: string }) =>
    request<AssessmentSummary>('POST', '/api/assessments', body),
  assessments: (params: { search?: string; status?: string; profile_id?: number; sort?: string; order?: string; limit?: number } = {}) =>
    request<{ total: number; items: AssessmentSummary[] }>('GET', `/api/assessments${q(params)}`),
  assessment: (id: number) => request<AssessmentDetail>('GET', `/api/assessments/${id}`),
  deleteAssessment: (id: number) => request<void>('DELETE', `/api/assessments/${id}`),
  deleteAllAssessments: () => request<{ deleted: number }>('DELETE', '/api/assessments'),
  stopAssessment: (id: number) => request<{ stopping: boolean }>('POST', `/api/assessments/${id}/stop`),
  events: (id: number, after: number) => request<EventPage>('GET', `/api/assessments/${id}/events?after=${after}`),
  report: (id: number) => request<Report>('GET', `/api/assessments/${id}/report.json`),
  reportPdfUrl: (id: number) => `/api/assessments/${id}/report.pdf`,
  reportJsonUrl: (id: number) => `/api/assessments/${id}/report.json`,

  findings: (params: { severity?: Severity | ''; search?: string; check_id?: string; latest_only?: boolean } = {}) =>
    request<FindingWithAssessment[]>('GET', `/api/findings${q(params)}`),

  settings: () => request<RunSettings>('GET', '/api/settings'),
  saveSettings: (s: RunSettings) => request<RunSettings>('PUT', '/api/settings', s),
  resetSettings: () => request<RunSettings>('POST', '/api/settings/reset'),
  limits: () => request<HardLimits>('GET', '/api/settings/limits'),
}
