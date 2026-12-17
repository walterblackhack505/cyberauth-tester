"""Lab protection profiles: schema + built-in presets."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class LabConfig(BaseModel):
    """Every protection mechanism of the lab, individually switchable."""

    model_config = ConfigDict(extra="forbid")

    # Rate limiting (per client, sliding window)
    rate_limit_enabled: bool = True
    rate_limit_requests: int = Field(10, ge=1, le=1000)
    rate_limit_window_seconds: int = Field(60, ge=1, le=3600)

    # Account lockout
    lockout_enabled: bool = True
    lockout_threshold: int = Field(5, ge=1, le=50)
    lockout_duration_seconds: int = Field(300, ge=1, le=86_400)

    # CAPTCHA simulation (arithmetic challenge after N failures)
    captcha_enabled: bool = True
    captcha_after_failures: int = Field(3, ge=1, le=50)

    # MFA simulation (one-time code for MFA-enrolled accounts)
    mfa_enabled: bool = True

    # Progressive login throttling (delay grows with failures)
    throttling_enabled: bool = True
    throttle_base_delay_ms: int = Field(100, ge=0, le=2000)
    throttle_max_delay_ms: int = Field(800, ge=0, le=5000)

    # Authentication error handling
    generic_error_messages: bool = True
    suppress_debug_errors: bool = True
    constant_time_user_lookup: bool = True

    # Session management
    secure_cookies: bool = True
    security_headers: bool = True
    session_rotation: bool = True
    server_side_logout: bool = True
    session_ttl_minutes: int = Field(30, ge=1, le=43_200)


HARDENED = LabConfig()

VULNERABLE = LabConfig(
    rate_limit_enabled=False,
    lockout_enabled=False,
    captcha_enabled=False,
    mfa_enabled=False,
    throttling_enabled=False,
    generic_error_messages=False,
    suppress_debug_errors=False,
    constant_time_user_lookup=False,
    secure_cookies=False,
    security_headers=False,
    session_rotation=False,
    server_side_logout=False,
    session_ttl_minutes=43_200,
)

PARTIAL = LabConfig(
    rate_limit_enabled=True,
    rate_limit_requests=15,
    lockout_enabled=False,
    captcha_enabled=False,
    mfa_enabled=True,
    throttling_enabled=False,
    generic_error_messages=True,
    suppress_debug_errors=True,
    constant_time_user_lookup=False,
    secure_cookies=True,
    security_headers=False,
    session_rotation=True,
    server_side_logout=True,
    session_ttl_minutes=1440,
)

BUILTIN_PROFILES: list[dict] = [
    {
        "slug": "hardened",
        "name": "Hardened",
        "description": "All protections enabled. Reference configuration following OWASP guidance.",
        "config": HARDENED,
    },
    {
        "slug": "vulnerable",
        "name": "Intentionally Vulnerable",
        "description": "Every protection disabled. Used to demonstrate what the tester detects.",
        "config": VULNERABLE,
    },
    {
        "slug": "partial",
        "name": "Partially Protected",
        "description": "Typical real-world mix: rate limiting and MFA, but no lockout, CAPTCHA or headers.",
        "config": PARTIAL,
    },
]

BUILTIN_BY_SLUG = {p["slug"]: p for p in BUILTIN_PROFILES}


def mechanism_summary(cfg: LabConfig) -> dict[str, bool]:
    """Compact on/off map used by the dashboard and comparison view."""
    return {
        "rate_limiting": cfg.rate_limit_enabled,
        "account_lockout": cfg.lockout_enabled,
        "captcha": cfg.captcha_enabled,
        "mfa": cfg.mfa_enabled,
        "throttling": cfg.throttling_enabled,
        "error_handling": cfg.generic_error_messages and cfg.suppress_debug_errors,
        "session_hardening": cfg.secure_cookies and cfg.session_rotation and cfg.server_side_logout,
        "security_headers": cfg.security_headers,
    }
