"""Bounded, local-only authentication security checks.

Safety properties enforced here:
  * The only reachable target is the in-process lab app (ASGITransport) at a
    fixed internal base URL; no user-supplied URL is ever accepted (no SSRF).
  * Every request goes through `RunContext.request`, which enforces the
    per-run request budget, the request interval and cancellation.
  * Only fixed synthetic credentials are used. Passwords are never written to
    events or logs.
"""
from __future__ import annotations

import asyncio
import math
import re
import statistics
import string
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx

from ..config import (
    HARD_MAX_ATTEMPTS_PER_CHECK,
    HARD_MAX_REQUEST_INTERVAL_MS,
    HARD_MAX_REQUESTS_PER_RUN,
    HARD_MAX_TIMING_SAMPLES,
    LAB_INTERNAL_BASE_URL,
)
from ..lab.accounts import FIXED_WRONG_PASSWORDS, SYNTHETIC_ACCOUNTS
from ..lab.app import NAMESPACE_HEADER, SESSION_COOKIE, get_lab_app
from ..lab.state import lab_state
from .catalog import CHECKS

PASSWORDS = {a.username: a.password for a in SYNTHETIC_ACCOUNTS}
PROTECTION_ERRORS = {
    "rate_limited": "Rate limit triggered",
    "account_locked": "Account lockout active",
    "captcha_required": "CAPTCHA challenge required",
}


class RunCancelled(Exception):
    pass


class BudgetExceeded(Exception):
    pass


def ensure_internal_target(url: str) -> str:
    """Defence in depth against SSRF: only the internal lab base URL is allowed."""
    base = urlsplit(LAB_INTERNAL_BASE_URL)
    parts = urlsplit(url)
    if (parts.scheme, parts.netloc) != (base.scheme, base.netloc) or parts.username or parts.password:
        raise ValueError(f"Refusing non-lab target: {parts.scheme}://{parts.netloc}")
    return url


@dataclass
class RunLimits:
    failed_login_attempts: int = 6
    lockout_attempts: int = 8
    rate_limit_burst: int = 20
    timing_samples: int = 5
    request_interval_ms: int = 0
    max_requests_per_run: int = 200

    def clamp(self) -> RunLimits:
        """Apply hard server-side caps regardless of what was stored or requested."""
        return RunLimits(
            failed_login_attempts=max(1, min(self.failed_login_attempts, HARD_MAX_ATTEMPTS_PER_CHECK)),
            lockout_attempts=max(1, min(self.lockout_attempts, HARD_MAX_ATTEMPTS_PER_CHECK)),
            rate_limit_burst=max(1, min(self.rate_limit_burst, HARD_MAX_ATTEMPTS_PER_CHECK)),
            timing_samples=max(1, min(self.timing_samples, HARD_MAX_TIMING_SAMPLES)),
            request_interval_ms=max(0, min(self.request_interval_ms, HARD_MAX_REQUEST_INTERVAL_MS)),
            max_requests_per_run=max(1, min(self.max_requests_per_run, HARD_MAX_REQUESTS_PER_RUN)),
        )


@dataclass
class LabResponse:
    status: int
    elapsed_ms: float
    headers: httpx.Headers
    text: str
    data: dict[str, Any] | None

    @property
    def error(self) -> str | None:
        return (self.data or {}).get("error")

    @property
    def message(self) -> str:
        return str((self.data or {}).get("message", ""))

    def cookie(self, name: str = SESSION_COOKIE) -> dict[str, Any] | None:
        for raw in self.headers.get_list("set-cookie"):
            parsed = parse_set_cookie(raw)
            if parsed["name"] == name:
                return parsed
        return None


def parse_set_cookie(raw: str) -> dict[str, Any]:
    parts = [p.strip() for p in raw.split(";")]
    name, _, value = parts[0].partition("=")
    attrs: dict[str, str | bool] = {}
    for p in parts[1:]:
        k, eq, v = p.partition("=")
        attrs[k.strip().lower()] = v.strip() if eq else True
    return {"name": name.strip(), "value": value.strip().strip('"'), "attrs": attrs, "raw": raw}


Emit = Callable[[dict[str, Any]], Awaitable[None] | None]


@dataclass
class CheckOutcome:
    status: str  # passed | failed | warning | error | skipped
    summary: str
    findings: list[tuple[str, list[str]]] = field(default_factory=list)
    requests: int = 0
    duration_ms: float = 0.0


class RunContext:
    def __init__(self, profile_slug: str, namespace: str, limits: RunLimits,
                 emit: Emit | None = None, cancel: asyncio.Event | None = None):
        self.profile = profile_slug
        self.namespace = namespace
        self.limits = limits.clamp()
        self._emit = emit
        self.cancel = cancel or asyncio.Event()
        self.request_count = 0
        self.response_times: list[float] = []
        self.current_check: str | None = None
        self._client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=get_lab_app(), client=("127.0.0.1", 50000)),
            base_url=ensure_internal_target(LAB_INTERNAL_BASE_URL),
            headers={NAMESPACE_HEADER: namespace, "User-Agent": "CyberAuth-Tester/1.0 (local lab)"},
            follow_redirects=False,
            timeout=30.0,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def emit(self, kind: str, message: str, level: str = "info", **extra: Any) -> None:
        if self._emit is None:
            return
        res = self._emit({"kind": kind, "message": message, "level": level, "check_id": self.current_check, **extra})
        if asyncio.iscoroutine(res):
            await res

    def reset_lab(self) -> None:
        lab_state.reset(self.profile, self.namespace)

    def check_cancel(self) -> None:
        if self.cancel.is_set():
            raise RunCancelled()

    async def request(self, method: str, path: str, *, json: dict | None = None, content: bytes | None = None,
                      cookies: dict[str, str] | None = None, label: str = "") -> LabResponse:
        self.check_cancel()
        if self.request_count >= self.limits.max_requests_per_run:
            raise BudgetExceeded(f"Request budget of {self.limits.max_requests_per_run} reached")
        if self.request_count and self.limits.request_interval_ms:
            await asyncio.sleep(self.limits.request_interval_ms / 1000)
            self.check_cancel()
        if not path.startswith("/") or "//" in path or "\\" in path or "@" in path:
            raise ValueError("Invalid lab path")
        url = ensure_internal_target(f"{LAB_INTERNAL_BASE_URL}/{self.profile}{path}")
        headers = {}
        if cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
        self.request_count += 1
        start = time.perf_counter()
        resp = await self._client.request(method, url, json=json, content=content, headers=headers)
        elapsed = (time.perf_counter() - start) * 1000
        self._client.cookies.clear()  # cookies are managed explicitly per request
        try:
            data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else None
        except ValueError:
            data = None
        lr = LabResponse(resp.status_code, elapsed, resp.headers, resp.text, data if isinstance(data, dict) else None)
        self.response_times.append(elapsed)

        level = "success" if resp.status_code < 300 else "warning" if resp.status_code < 500 else "critical"
        outcome = lr.error or ("mfa_required" if (lr.data or {}).get("mfa_required") else "ok" if resp.status_code < 300 else "")
        msg = f"{method} /{self.profile}{path}"
        if label:
            msg += f"  {label}"
        msg += f"  → {resp.status_code}" + (f" {outcome}" if outcome else "")
        await self.emit("request", msg, level, method=method, path=f"/{self.profile}{path}",
                        status_code=resp.status_code, elapsed_ms=round(elapsed, 2))
        if lr.error in PROTECTION_ERRORS:
            await self.emit("protection", PROTECTION_ERRORS[lr.error], "success")
        elif (lr.data or {}).get("mfa_required"):
            await self.emit("protection", "MFA challenge issued", "success")
        return lr

    # ---- helpers --------------------------------------------------------
    async def login(self, username: str, password: str, cookies: dict[str, str] | None = None,
                    label: str | None = None) -> LabResponse:
        # Passwords never go into the label: only whether it is the known-correct one.
        kind = "correct password" if PASSWORDS.get(username) == password else "fixed wrong password"
        return await self.request("POST", "/login", json={"username": username, "password": password},
                                  cookies=cookies, label=label or f"user={username} ({kind})")


# ===========================================================================
# Checks
# ===========================================================================

async def check_failed_login(ctx: RunContext) -> CheckOutcome:
    ctx.reset_lab()
    n = ctx.limits.failed_login_attempts
    results: list[LabResponse] = []
    for i in range(n):
        r = await ctx.login("alice.test", FIXED_WRONG_PASSWORDS[i])
        results.append(r)
        if r.error in ("rate_limited", "account_locked"):
            break

    errors = [r.error for r in results]
    statuses = sorted({r.status for r in results})
    verification = [r for r in results if r.error in ("invalid_credentials", "wrong_password", "user_not_found")]
    throttled = len(verification) >= 2 and max(r.elapsed_ms for r in verification[1:]) - verification[0].elapsed_ms >= 50
    captcha = "captcha_required" in errors
    locked = "account_locked" in errors
    limited = "rate_limited" in errors
    server_errors = [r for r in results if r.status >= 500]

    evidence = [
        f"{len(results)} failed logins for synthetic account alice.test using fixed wrong passwords",
        f"Status codes observed: {', '.join(map(str, statuses))}",
        "Response times (ms): " + ", ".join(f"{r.elapsed_ms:.0f}" for r in results),
    ]
    findings: list[tuple[str, list[str]]] = []
    failures_counted = sum(1 for r in results if r.status in (401, 404))
    if not throttled and len(verification) >= 3:
        findings.append(("NO_THROTTLING", evidence + [
            f"First failure {verification[0].elapsed_ms:.0f} ms, last failure {verification[-1].elapsed_ms:.0f} ms — no back-off"]))
    if not captcha and failures_counted >= 4:
        findings.append(("NO_CAPTCHA", evidence + [f"{failures_counted} consecutive failures without a CAPTCHA challenge"]))

    protections = [name for flag, name in [(throttled, "progressive throttling"), (captcha, "CAPTCHA"),
                                           (locked, "lockout"), (limited, "rate limiting")] if flag]
    summary = (f"{len(results)} failed attempts; protections observed: {', '.join(protections) or 'none'}.")
    if server_errors:
        summary += f" {len(server_errors)} server error(s) returned."
    status = "failed" if findings else ("warning" if server_errors else "passed")
    return CheckOutcome(status, summary, findings)


async def check_account_lockout(ctx: RunContext) -> CheckOutcome:
    ctx.reset_lab()
    n = ctx.limits.lockout_attempts
    locked_at = None
    last: LabResponse | None = None
    for i in range(n):
        last = await ctx.login("bob.test", FIXED_WRONG_PASSWORDS[i])
        if last.error == "account_locked":
            locked_at = i + 1
            break
        if last.error == "rate_limited":
            break
    final = await ctx.login("bob.test", PASSWORDS["bob.test"], label="user=bob.test (correct password, post-failure verification)")

    if locked_at or final.error == "account_locked":
        where = f"after {locked_at - 1} failed attempts" if locked_at else f"within {n} failed attempts"
        return CheckOutcome("passed", f"Account locked {where}; correct password refused with HTTP {final.status}.")
    if final.status == 200 and final.data and final.data.get("ok"):
        return CheckOutcome("failed", f"No lockout after {n} consecutive failures; correct password still accepted.", [(
            "NO_ACCOUNT_LOCKOUT",
            [f"{n} consecutive failed logins for synthetic account bob.test",
             f"Last failure: HTTP {last.status if last else '-'} ({last.error if last else '-'})",
             f"Correct password afterwards: HTTP {final.status} — authentication succeeded"],
        )])
    if final.error == "rate_limited" or (last and last.error == "rate_limited"):
        return CheckOutcome("warning", "Rate limiting interrupted the check before lockout could be verified.")
    if final.error == "captcha_required":
        return CheckOutcome("warning", f"CAPTCHA gate active, but no lockout within {n} attempts. "
                                       "Increase lockout attempts in Settings to verify the threshold.")
    return CheckOutcome("warning", f"Inconclusive: final response HTTP {final.status} ({final.error}).")


async def check_rate_limiting(ctx: RunContext) -> CheckOutcome:
    ctx.reset_lab()
    n = ctx.limits.rate_limit_burst
    start = time.perf_counter()
    hit: LabResponse | None = None
    sent = 0
    for i in range(n):
        r = await ctx.login(f"probe.user{i:02d}", FIXED_WRONG_PASSWORDS[0], label=f"user=probe.user{i:02d} (non-existent)")
        sent += 1
        if r.status == 429:
            hit = r
            break
    elapsed = (time.perf_counter() - start) * 1000
    if hit:
        retry = hit.headers.get("retry-after")
        return CheckOutcome("passed" if retry else "warning",
                            f"HTTP 429 returned after {sent} requests" + (f" (Retry-After: {retry}s)." if retry else
                                                                          " but without a Retry-After header."))
    return CheckOutcome("failed", f"No rate limiting observed within {n} requests ({elapsed:.0f} ms).", [(
        "NO_RATE_LIMITING",
        [f"{n} login requests from one client in {elapsed:.0f} ms", "No HTTP 429 response received",
         f"~{n / max(elapsed / 1000, 0.001):.0f} requests/second accepted"],
    )])


async def check_response_time(ctx: RunContext) -> CheckOutcome:
    k = ctx.limits.timing_samples
    existing: list[float] = []
    missing: list[float] = []
    for i in range(k):
        pairs = [("alice.test", existing), (f"ghost.user{i:02d}", missing)]
        if i % 2:
            pairs.reverse()
        for user, bucket in pairs:
            ctx.reset_lab()  # isolate timing from throttling / rate limiting
            r = await ctx.login(user, FIXED_WRONG_PASSWORDS[i],
                                label=f"user={user} ({'existing' if user == 'alice.test' else 'non-existent'}, timing sample {i + 1})")
            if r.status in (401, 404):
                bucket.append(r.elapsed_ms)
    ctx.reset_lab()
    if len(existing) < 2 or len(missing) < 2:
        return CheckOutcome("warning", "Not enough valid timing samples collected.")
    med_e, med_m = statistics.median(existing), statistics.median(missing)
    diff = med_e - med_m
    summary = f"Median existing user {med_e:.1f} ms vs. non-existent user {med_m:.1f} ms (difference {diff:+.1f} ms, n={k})."
    await ctx.emit("info", summary)
    if diff >= 10 and med_e >= 1.8 * max(med_m, 0.1):
        return CheckOutcome("failed", summary, [("USER_ENUMERATION_TIMING", [
            f"Existing user (alice.test) samples (ms): {', '.join(f'{x:.1f}' for x in existing)}",
            f"Non-existent user samples (ms): {', '.join(f'{x:.1f}' for x in missing)}",
            f"Median difference {diff:.1f} ms ({med_e / max(med_m, 0.1):.1f}× slower for existing user)",
        ])])
    return CheckOutcome("passed", summary)


async def check_error_handling(ctx: RunContext) -> CheckOutcome:
    ctx.reset_lab()
    unknown = await ctx.login("ghost.user", FIXED_WRONG_PASSWORDS[0], label="user=ghost.user (non-existent)")
    wrong = await ctx.login("alice.test", FIXED_WRONG_PASSWORDS[0])
    missing_field = await ctx.request("POST", "/login", json={"username": "alice.test"}, label="malformed: missing password")
    oversized = await ctx.request("POST", "/login", json={"username": "a" * 300, "password": "x"}, label="malformed: oversized username")
    bad_json = await ctx.request("POST", "/login", content=b"{not-json", label="malformed: invalid JSON")

    findings: list[tuple[str, list[str]]] = []
    if unknown.status != wrong.status or unknown.message != wrong.message:
        findings.append(("USER_ENUMERATION_MESSAGES", [
            f"Unknown user → HTTP {unknown.status}: \"{unknown.message}\"",
            f"Known user, wrong password → HTTP {wrong.status}: \"{wrong.message}\"",
        ]))
    leaks = []
    for label, r in [("missing password", missing_field), ("oversized username", oversized), ("invalid JSON", bad_json)]:
        markers = [m for m in ("Traceback", "File \"", "DB_DSN", "SELECT ") if m in r.text]
        if r.status >= 500 or markers:
            leaks.append(f"{label} → HTTP {r.status}; response contains: {', '.join(markers) or 'server error'}")
    if leaks:
        findings.append(("VERBOSE_ERRORS", leaks))
    summary = (f"Unknown user → {unknown.status}, wrong password → {wrong.status}; malformed requests → "
               f"{missing_field.status}/{oversized.status}/{bad_json.status}.")
    return CheckOutcome("failed" if findings else "passed", summary, findings)


def _mask(sid: str) -> str:
    return sid if len(sid) <= 12 else f"{sid[:6]}…{sid[-4:]} (len {len(sid)})"


def session_id_entropy_bits(sid: str) -> float:
    charset = 0
    if any(c in string.ascii_lowercase for c in sid):
        charset += 26
    if any(c in string.ascii_uppercase for c in sid):
        charset += 26
    if any(c in string.digits for c in sid):
        charset += 10
    if any(c in "-_" for c in sid):
        charset += 2
    return len(sid) * math.log2(max(charset, 2))


def looks_sequential(ids: list[str]) -> bool:
    nums = []
    for s in ids:
        m = re.search(r"(\d+)$", s)
        if not m:
            return False
        nums.append(int(m.group(1)))
    prefixes = {re.sub(r"\d+$", "", s) for s in ids}
    return len(prefixes) == 1 and len(nums) >= 2 and all(0 < b - a <= 10 for a, b in zip(nums, nums[1:]))


async def check_session_security(ctx: RunContext) -> CheckOutcome:
    ctx.reset_lab()
    user, pw = "alice.test", PASSWORDS["alice.test"]
    fixed = "fixated-session-0001"
    r1 = await ctx.login(user, pw, cookies={SESSION_COOKIE: fixed}, label=f"user={user} (correct password, pre-set session cookie)")
    r2 = await ctx.login(user, pw)
    r3 = await ctx.login(user, pw)
    cookies = [r.cookie() for r in (r1, r2, r3)]
    if not all(cookies):
        return CheckOutcome("error", "Login did not issue a session cookie; cannot analyse sessions.")
    sid1, sid2, sid3 = (c["value"] for c in cookies)  # type: ignore[index]
    findings: list[tuple[str, list[str]]] = []

    if sid1 == fixed:
        findings.append(("SESSION_FIXATION", [
            f"Request carried attacker-chosen cookie {SESSION_COOKIE}={fixed}",
            f"After successful login the server issued the same ID: {sid1}",
        ]))

    sample = [s for s in (sid1, sid2, sid3) if s != fixed]
    bits = min(session_id_entropy_bits(s) for s in sample)
    if looks_sequential(sample) or bits < 128:
        findings.append(("PREDICTABLE_SESSION_ID", [
            f"Session IDs issued: {', '.join(_mask(s) for s in sample)}",
            f"Estimated maximum entropy ≈ {bits:.0f} bits" + (" — IDs are sequential" if looks_sequential(sample) else ""),
        ]))

    me1 = await ctx.request("GET", "/me", cookies={SESSION_COOKIE: sid2}, label="access protected resource")
    await ctx.request("POST", "/logout", cookies={SESSION_COOKIE: sid2}, label="logout")
    me2 = await ctx.request("GET", "/me", cookies={SESSION_COOKIE: sid2}, label="reuse session after logout")
    if me2.status == 200:
        findings.append(("NO_SERVER_LOGOUT", [
            f"GET /me before logout → {me1.status}", "POST /logout → session cookie cleared client-side",
            f"GET /me with the same session ID after logout → {me2.status} (still authenticated)",
        ]))
    ttl = (me1.data or {}).get("expires_in_seconds")
    if isinstance(ttl, int) and ttl > 86_400:
        findings.append(("LONG_SESSION_LIFETIME", [f"Server-side session lifetime ≈ {ttl / 3600:.0f} hours"]))

    summary = (f"Fixation {'VULNERABLE' if sid1 == fixed else 'resisted'}; ID entropy ≈ {bits:.0f} bits; "
               f"post-logout reuse → HTTP {me2.status}; lifetime {ttl if ttl is not None else '?'} s.")
    return CheckOutcome("failed" if findings else "passed", summary, findings)


async def check_cookie_security(ctx: RunContext) -> CheckOutcome:
    ctx.reset_lab()
    r = await ctx.login("alice.test", PASSWORDS["alice.test"])
    c = r.cookie()
    if not c:
        return CheckOutcome("error", f"No session cookie issued (HTTP {r.status}).")
    attrs = c["attrs"]
    redacted_raw = c["raw"].replace(c["value"], _mask(c["value"]))
    ev = [f"Set-Cookie: {redacted_raw}"]
    findings: list[tuple[str, list[str]]] = []
    if "httponly" not in attrs:
        findings.append(("COOKIE_NO_HTTPONLY", ev))
    if "secure" not in attrs:
        findings.append(("COOKIE_NO_SECURE", ev))
    samesite = str(attrs.get("samesite", "")).lower()
    if samesite not in ("strict", "lax"):
        findings.append(("COOKIE_NO_SAMESITE", ev))
    flags = [f for f in ("HttpOnly", "Secure") if f.lower() in attrs] + ([f"SameSite={attrs['samesite']}"] if samesite else [])
    return CheckOutcome("failed" if findings else "passed",
                        f"Session cookie flags: {', '.join(flags) or 'none'}.", findings)


async def check_security_headers(ctx: RunContext) -> CheckOutcome:
    ctx.reset_lab()
    page = await ctx.request("GET", "/login", label="login page")
    post = await ctx.login("alice.test", FIXED_WRONG_PASSWORDS[0])
    h = page.headers
    findings: list[tuple[str, list[str]]] = []
    present = []

    def ev(name: str) -> list[str]:
        return [f"GET /{ctx.profile}/login → {name}: (absent)"]

    csp = h.get("content-security-policy", "")
    (present.append("CSP") if csp else findings.append(("MISSING_CSP", ev("Content-Security-Policy"))))
    if h.get("x-frame-options") or "frame-ancestors" in csp:
        present.append("X-Frame-Options")
    else:
        findings.append(("MISSING_XFO", ev("X-Frame-Options")))
    (present.append("X-Content-Type-Options") if h.get("x-content-type-options", "").lower() == "nosniff"
     else findings.append(("MISSING_XCTO", ev("X-Content-Type-Options"))))
    (present.append("HSTS") if h.get("strict-transport-security") else findings.append(("MISSING_HSTS", ev("Strict-Transport-Security"))))
    (present.append("Referrer-Policy") if h.get("referrer-policy") else findings.append(("MISSING_REFERRER_POLICY", ev("Referrer-Policy"))))
    cc = post.headers.get("cache-control", "")
    if "no-store" in cc.lower():
        present.append("Cache-Control: no-store")
    else:
        findings.append(("AUTH_CACHEABLE", [f"POST /{ctx.profile}/login → Cache-Control: {cc or '(absent)'}"]))
    disclosed = [f"{k}: {h.get(k)}" for k in ("server", "x-powered-by") if h.get(k) and re.search(r"\d", h.get(k, ""))]
    if disclosed:
        findings.append(("TECH_DISCLOSURE", disclosed))
    return CheckOutcome("failed" if findings else "passed",
                        f"Present: {', '.join(present) or 'none'}; {len(findings)} header issue(s).", findings)


async def check_mfa_enforcement(ctx: RunContext) -> CheckOutcome:
    ctx.reset_lab()
    user = "carol.admin"
    r = await ctx.login(user, PASSWORDS[user])
    if r.status == 200 and (r.data or {}).get("mfa_required"):
        cid = r.data["challenge_id"]  # type: ignore[index]
        if r.cookie():
            return CheckOutcome("failed", "Session cookie issued before MFA completed.",
                                [("MFA_NOT_ENFORCED", ["Password step returned a session cookie alongside the MFA challenge"])])
        sim = await ctx.request("GET", f"/mfa/simulator/{cid}", label="simulated authenticator app")
        code = (sim.data or {}).get("code", "")
        v = await ctx.request("POST", "/mfa/verify", json={"challenge_id": cid, "code": code}, label="submit MFA code (simulated)")
        if v.status == 200 and v.cookie():
            return CheckOutcome("passed", "Password alone returned an MFA challenge; session issued only after the second factor.")
        return CheckOutcome("warning", f"MFA challenge issued but verification returned HTTP {v.status}.")
    if r.status == 200 and r.cookie():
        return CheckOutcome("failed", "Privileged account received a session with password only.", [(
            "MFA_NOT_ENFORCED",
            [f"POST /{ctx.profile}/login for {user} (MFA enrolled, role=admin) → HTTP 200",
             "Response set a session cookie without any second-factor challenge"],
        )])
    return CheckOutcome("error", f"Unexpected login response HTTP {r.status} ({r.error}).")


CHECK_FUNCS: dict[str, Callable[[RunContext], Awaitable[CheckOutcome]]] = {
    "failed_login": check_failed_login,
    "account_lockout": check_account_lockout,
    "rate_limiting": check_rate_limiting,
    "response_time": check_response_time,
    "error_handling": check_error_handling,
    "session_security": check_session_security,
    "cookie_security": check_cookie_security,
    "security_headers": check_security_headers,
    "mfa_enforcement": check_mfa_enforcement,
}


async def run_checks(ctx: RunContext, checks: list[str],
                     on_result: Callable[[str, CheckOutcome], Awaitable[None]] | None = None) -> dict[str, CheckOutcome]:
    """Run the selected checks in order. Raises RunCancelled if stopped."""
    results: dict[str, CheckOutcome] = {}
    try:
        for i, cid in enumerate(checks):
            ctx.current_check = cid
            name = CHECKS[cid]["name"]
            await ctx.emit("info", f"[{i + 1}/{len(checks)}] {name}", "info")
            before = ctx.request_count
            t0 = time.perf_counter()
            try:
                outcome = await CHECK_FUNCS[cid](ctx)
            except BudgetExceeded as e:
                outcome = CheckOutcome("error", str(e))
            outcome.requests = ctx.request_count - before
            outcome.duration_ms = (time.perf_counter() - t0) * 1000
            results[cid] = outcome
            level = {"passed": "success", "failed": "critical", "warning": "warning"}.get(outcome.status, "warning")
            await ctx.emit("result", f"{name}: {outcome.status.upper()} — {outcome.summary}", level)
            if on_result:
                await on_result(cid, outcome)
            if ctx.request_count >= ctx.limits.max_requests_per_run:
                for rest in checks[i + 1:]:
                    results[rest] = CheckOutcome("skipped", "Skipped: request budget exhausted.")
                    if on_result:
                        await on_result(rest, results[rest])
                break
    finally:
        ctx.current_check = None
        ctx.reset_lab()
    return results
