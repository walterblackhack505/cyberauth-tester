export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'info'
export type RunStatus = 'queued' | 'running' | 'completed' | 'stopped' | 'failed'
export type CheckStatus = 'passed' | 'failed' | 'warning' | 'error' | 'skipped'

export interface LabConfig {
  rate_limit_enabled: boolean
  rate_limit_requests: number
  rate_limit_window_seconds: number
  lockout_enabled: boolean
  lockout_threshold: number
  lockout_duration_seconds: number
  captcha_enabled: boolean
  captcha_after_failures: number
  mfa_enabled: boolean
  throttling_enabled: boolean
  throttle_base_delay_ms: number
  throttle_max_delay_ms: number
  generic_error_messages: boolean
  suppress_debug_errors: boolean
  constant_time_user_lookup: boolean
  secure_cookies: boolean
  security_headers: boolean
  session_rotation: boolean
  server_side_logout: boolean
  session_ttl_minutes: number
}

export type Mechanisms = Record<string, boolean>

export interface Profile {
  id: number
  slug: string
  name: string
  description: string
  config: LabConfig
  is_builtin: boolean
  updated_at: string
  mechanisms: Mechanisms
}

export interface CheckInfo { id: string; name: string; description: string }

export interface AssessmentSummary {
  id: number
  name: string
  profile_id: number | null
  profile_slug: string
  profile_name: string
  checks: string[]
  status: RunStatus
  score: number | null
  total_requests: number
  avg_response_ms: number | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  finding_counts: Partial<Record<Severity, number>>
  error: string | null
}

export interface CheckResult {
  check_id: string
  name: string
  status: CheckStatus
  summary: string
  requests: number
  duration_ms: number
}

export interface Finding {
  id: number
  assessment_id: number
  check_id: string
  key: string
  name: string
  severity: Severity
  cwe: string
  owasp: string
  description: string
  impact: string
  remediation: string
  evidence: string[]
}

export interface FindingWithAssessment extends Finding {
  assessment_name: string
  profile_name: string
  created_at: string
}

export interface AssessmentDetail extends AssessmentSummary {
  limits: Record<string, number>
  profile_snapshot: LabConfig
  check_results: CheckResult[]
  findings: Finding[]
}

export interface TestEvent {
  seq: number
  ts: string
  check_id: string | null
  kind: 'request' | 'protection' | 'info' | 'result' | 'error'
  level: 'info' | 'success' | 'warning' | 'critical'
  method: string | null
  path: string | null
  status_code: number | null
  elapsed_ms: number | null
  message: string
}

export interface EventPage {
  status: RunStatus
  events: TestEvent[]
  total_requests: number
  progress: number
}

export interface Dashboard {
  total_tests: number
  completed_tests: number
  total_requests: number
  vulnerabilities: number
  open_high_critical: number
  security_score: number | null
  average_score: number | null
  severity: { severity: Severity; count: number }[]
  profiles: {
    id: number; slug: string; name: string; mechanisms: Mechanisms
    enabled: number; total: number; latest_score: number | null; latest_assessment_id: number | null
  }[]
  recent: AssessmentSummary[]
  response_times: { n: number; ms: number; status: number; check: string }[]
  response_source: { id: number; name: string; profile_name: string } | null
  score_trend: { id: number; label: string; score: number; profile: string; findings: number }[]
}

export interface RunSettings {
  failed_login_attempts: number
  lockout_attempts: number
  rate_limit_burst: number
  timing_samples: number
  request_interval_ms: number
  max_requests_per_run: number
}

export interface HardLimits {
  max_attempts_per_check: number
  max_timing_samples: number
  max_request_interval_ms: number
  max_requests_per_run: number
}

export interface SyntheticAccount {
  username: string
  password: string
  role: string
  mfa_enrolled: boolean
  display_name: string
}

export interface PlaygroundResponse {
  request: string
  status_code: number
  elapsed_ms: number
  headers: Record<string, string>
  body: unknown
  session_cookie: string | null
}

export interface Report {
  report_version: string
  generated_at: string
  scope: { target: string; note: string }
  assessment: {
    id: number; name: string; status: RunStatus
    profile: { slug: string; name: string; mechanisms: Mechanisms; configuration: LabConfig }
    started_at: string | null; finished_at: string | null; duration_seconds: number | null
    total_requests: number; avg_response_ms: number | null; limits: Record<string, number>
  }
  summary: { security_score: number | null; rating: string; total_findings: number; by_severity: Record<Severity, number> }
  checks: (CheckResult & { id: string; description: string })[]
  vulnerabilities: {
    id: string; key: string; name: string; severity: Severity; cwe: string; cwe_url: string; owasp: string
    check: string; description: string; evidence: string[]; impact: string; remediation: string
  }[]
}
