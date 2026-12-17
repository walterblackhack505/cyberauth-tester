"""Tester engine: detection accuracy, safety limits, cancellation and redaction."""
import asyncio

import pytest

from app.config import HARD_MAX_ATTEMPTS_PER_CHECK, HARD_MAX_REQUESTS_PER_RUN
from app.lab.accounts import SYNTHETIC_ACCOUNTS
from app.tester.catalog import DEFAULT_CHECK_ORDER, VULNS, compute_score
from app.tester.engine import (
    RunCancelled,
    RunContext,
    RunLimits,
    ensure_internal_target,
    looks_sequential,
    parse_set_cookie,
    run_checks,
)


def run(profile, checks=DEFAULT_CHECK_ORDER, limits=None, cancel_after=None):
    events = []

    async def go():
        cancel = asyncio.Event()

        def emit(ev):
            events.append(ev)
            if cancel_after and sum(e["kind"] == "request" for e in events) >= cancel_after:
                cancel.set()

        ctx = RunContext(profile, f"test-{profile}", limits or RunLimits(), emit=emit, cancel=cancel)
        try:
            return await run_checks(ctx, list(checks)), ctx
        finally:
            await ctx.close()

    res, ctx = asyncio.run(go())
    return res, ctx, events


def finding_keys(results):
    return {k for o in results.values() for k, _ in o.findings}


def test_hardened_profile_passes_everything():
    results, _, _ = run("hardened")
    assert {o.status for o in results.values()} == {"passed"}, {k: o.summary for k, o in results.items()}
    assert finding_keys(results) == set()


def test_vulnerable_profile_detects_all_weaknesses():
    results, _, _ = run("vulnerable")
    keys = finding_keys(results)
    expected = {
        "NO_ACCOUNT_LOCKOUT", "NO_RATE_LIMITING", "NO_THROTTLING", "NO_CAPTCHA", "USER_ENUMERATION_MESSAGES",
        "USER_ENUMERATION_TIMING", "VERBOSE_ERRORS", "SESSION_FIXATION", "PREDICTABLE_SESSION_ID",
        "NO_SERVER_LOGOUT", "LONG_SESSION_LIFETIME", "COOKIE_NO_HTTPONLY", "COOKIE_NO_SECURE",
        "COOKIE_NO_SAMESITE", "MISSING_CSP", "MISSING_XFO", "MISSING_XCTO", "MISSING_HSTS",
        "MISSING_REFERRER_POLICY", "AUTH_CACHEABLE", "TECH_DISCLOSURE", "MFA_NOT_ENFORCED",
    }
    assert expected <= keys
    assert all(o.status == "failed" for o in results.values())
    assert compute_score([VULNS[k].severity for k in keys]) == 0


def test_partial_profile_mixed_results():
    results, _, _ = run("partial")
    assert results["rate_limiting"].status == "passed"
    assert results["mfa_enforcement"].status == "passed"
    assert results["account_lockout"].status == "failed"
    assert results["security_headers"].status == "failed"


def test_every_finding_has_cwe_and_owasp():
    for v in VULNS.values():
        assert v.cwe.startswith("CWE-") and v.owasp.startswith("A0")
        assert v.severity in {"critical", "high", "medium", "low", "info"}
        assert v.remediation and v.impact and v.description


def test_request_budget_is_enforced():
    limits = RunLimits(max_requests_per_run=5)
    results, ctx, _ = run("vulnerable", limits=limits)
    assert ctx.request_count == 5
    assert results["failed_login"].status == "error"
    assert all(results[c].status == "skipped" for c in DEFAULT_CHECK_ORDER[1:])


def test_limits_are_clamped_to_hard_caps():
    c = RunLimits(failed_login_attempts=10_000, max_requests_per_run=10**6, request_interval_ms=-5).clamp()
    assert c.failed_login_attempts == HARD_MAX_ATTEMPTS_PER_CHECK
    assert c.max_requests_per_run == HARD_MAX_REQUESTS_PER_RUN
    assert c.request_interval_ms == 0


@pytest.mark.parametrize("url", [
    "http://169.254.169.254/latest/meta-data", "https://example.com/login", "http://lab.internal@evil.com/",
    "http://localhost:8000/api", "file:///etc/passwd", "https://lab.internal/x",
])
def test_ssrf_guard_rejects_non_lab_targets(url):
    with pytest.raises(ValueError):
        ensure_internal_target(url)


def test_ssrf_guard_allows_lab():
    assert ensure_internal_target("http://lab.internal/hardened/login")


def test_cancellation_stops_run():
    with pytest.raises(RunCancelled):
        run("vulnerable", cancel_after=3)


def test_passwords_never_appear_in_events():
    _, _, events = run("vulnerable")
    blob = "\n".join(str(e) for e in events)
    for acc in SYNTHETIC_ACCOUNTS:
        assert acc.password not in blob
    assert "wrong-password-0" not in blob


def test_cookie_parser_and_sequence_detection():
    c = parse_set_cookie("lab_session=abc; HttpOnly; Path=/; SameSite=strict")
    assert c["name"] == "lab_session" and c["attrs"]["httponly"] is True and c["attrs"]["samesite"] == "strict"
    assert looks_sequential(["sess1001", "sess1002", "sess1003"])
    assert not looks_sequential(["Xf3k_a9", "Qz81-bb"])
