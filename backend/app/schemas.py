from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator

from .config import (
    HARD_MAX_ATTEMPTS_PER_CHECK,
    HARD_MAX_REQUEST_INTERVAL_MS,
    HARD_MAX_REQUESTS_PER_RUN,
    HARD_MAX_TIMING_SAMPLES,
)
from .lab.profiles import LabConfig
from .tester.catalog import CheckId


def _utc_iso(d: datetime) -> str:
    """SQLite drops tz info; all stored datetimes are UTC, so mark them explicitly."""
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


UTCDateTime = Annotated[datetime, PlainSerializer(_utc_iso, return_type=str, when_used="json")]

SAFE_TEXT = r"^[\w\s.,:;()\-#'/&+@!?]*$"


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- lab profiles
class ProfileOut(ORM):
    id: int
    slug: str
    name: str
    description: str
    config: LabConfig
    is_builtin: bool
    updated_at: UTCDateTime
    mechanisms: dict[str, bool] = {}


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(None, min_length=1, max_length=80, pattern=SAFE_TEXT)
    description: str | None = Field(None, max_length=400, pattern=SAFE_TEXT)
    config: LabConfig | None = None


class ProfileCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80, pattern=SAFE_TEXT)
    description: str = Field("", max_length=400, pattern=SAFE_TEXT)
    base_profile_id: int | None = None
    config: LabConfig | None = None


class PlaygroundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["login", "captcha", "mfa_simulator", "mfa_verify", "me", "logout", "login_page"]
    username: str | None = Field(None, max_length=128)
    password: str | None = Field(None, max_length=128)
    captcha_id: str | None = Field(None, max_length=64)
    captcha_answer: str | None = Field(None, max_length=16)
    challenge_id: str | None = Field(None, max_length=64, pattern=r"^[A-Za-z0-9_\-]*$")
    code: str | None = Field(None, max_length=12, pattern=r"^\d*$")


class PlaygroundResponse(BaseModel):
    request: str
    status_code: int
    elapsed_ms: float
    headers: dict[str, str]
    body: Any
    session_cookie: str | None = None


# ---------------------------------------------------------------- assessments
class AssessmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(None, max_length=120, pattern=SAFE_TEXT)
    profile_id: int = Field(ge=1)
    checks: list[CheckId] = Field(min_length=1, max_length=len(CheckId))

    @field_validator("checks")
    @classmethod
    def unique_checks(cls, v: list[CheckId]) -> list[CheckId]:
        if len(set(v)) != len(v):
            raise ValueError("checks must be unique")
        return v


class CheckResultOut(ORM):
    check_id: str
    name: str
    status: str
    summary: str
    requests: int
    duration_ms: float


class FindingOut(ORM):
    id: int
    assessment_id: int
    check_id: str
    key: str
    name: str
    severity: str
    cwe: str
    owasp: str
    description: str
    impact: str
    remediation: str
    evidence: list[str]


class FindingWithAssessment(FindingOut):
    assessment_name: str
    profile_name: str
    created_at: UTCDateTime


class AssessmentSummary(ORM):
    id: int
    name: str
    profile_id: int | None
    profile_slug: str
    profile_name: str
    checks: list[str]
    status: str
    score: int | None
    total_requests: int
    avg_response_ms: float | None
    created_at: UTCDateTime
    started_at: UTCDateTime | None
    finished_at: UTCDateTime | None
    finding_counts: dict[str, int] = {}
    error: str | None = None


class AssessmentDetail(AssessmentSummary):
    limits: dict[str, Any]
    profile_snapshot: dict[str, Any]
    check_results: list[CheckResultOut]
    findings: list[FindingOut]


class EventOut(ORM):
    seq: int
    ts: UTCDateTime
    check_id: str | None
    kind: str
    level: str
    method: str | None
    path: str | None
    status_code: int | None
    elapsed_ms: float | None
    message: str


class EventPage(BaseModel):
    status: str
    events: list[EventOut]
    total_requests: int
    progress: float


class Paginated(BaseModel):
    total: int
    items: list[AssessmentSummary]


# ---------------------------------------------------------------- settings
class RunSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    failed_login_attempts: int = Field(6, ge=1, le=HARD_MAX_ATTEMPTS_PER_CHECK)
    lockout_attempts: int = Field(8, ge=1, le=HARD_MAX_ATTEMPTS_PER_CHECK)
    rate_limit_burst: int = Field(20, ge=1, le=HARD_MAX_ATTEMPTS_PER_CHECK)
    timing_samples: int = Field(5, ge=2, le=HARD_MAX_TIMING_SAMPLES)
    request_interval_ms: int = Field(0, ge=0, le=HARD_MAX_REQUEST_INTERVAL_MS)
    max_requests_per_run: int = Field(200, ge=20, le=HARD_MAX_REQUESTS_PER_RUN)


class LimitsOut(BaseModel):
    max_attempts_per_check: int = HARD_MAX_ATTEMPTS_PER_CHECK
    max_timing_samples: int = HARD_MAX_TIMING_SAMPLES
    max_request_interval_ms: int = HARD_MAX_REQUEST_INTERVAL_MS
    max_requests_per_run: int = HARD_MAX_REQUESTS_PER_RUN
