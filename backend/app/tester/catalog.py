"""Check and vulnerability catalog (CWE / OWASP mappings)."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

A07 = "A07:2021 – Identification and Authentication Failures"
A05 = "A05:2021 – Security Misconfiguration"
A04 = "A04:2021 – Insecure Design"


class CheckId(str, Enum):
    failed_login = "failed_login"
    account_lockout = "account_lockout"
    rate_limiting = "rate_limiting"
    response_time = "response_time"
    error_handling = "error_handling"
    session_security = "session_security"
    cookie_security = "cookie_security"
    security_headers = "security_headers"
    mfa_enforcement = "mfa_enforcement"


CHECKS: dict[str, dict[str, str]] = {
    "failed_login": {
        "name": "Failed Login Handling",
        "description": "Sends a bounded series of fixed wrong passwords for a synthetic account and observes "
                       "status codes, throttling, CAPTCHA challenges and response consistency.",
    },
    "account_lockout": {
        "name": "Account Lockout Verification",
        "description": "Repeats failed logins up to the configured limit, then verifies that the correct "
                       "synthetic password is refused while the account is locked.",
    },
    "rate_limiting": {
        "name": "Rate Limiting Verification",
        "description": "Sends a bounded burst of login requests from one client and checks for HTTP 429 "
                       "with a Retry-After header.",
    },
    "response_time": {
        "name": "Response Time Analysis",
        "description": "Compares median response times for an existing vs. a non-existent synthetic "
                       "username to detect timing-based account enumeration.",
    },
    "error_handling": {
        "name": "Authentication Error Analysis",
        "description": "Compares error messages and status codes for unknown users, wrong passwords and "
                       "malformed requests; looks for stack traces and internal details.",
    },
    "session_security": {
        "name": "Session Security Analysis",
        "description": "Checks session ID randomness, fixation resistance, server-side logout and session lifetime.",
    },
    "cookie_security": {
        "name": "Cookie Security Checks",
        "description": "Inspects the session cookie for HttpOnly, Secure and SameSite attributes.",
    },
    "security_headers": {
        "name": "Security Header Analysis",
        "description": "Inspects login responses for CSP, X-Frame-Options, X-Content-Type-Options, HSTS, "
                       "Referrer-Policy, Cache-Control and technology disclosure headers.",
    },
    "mfa_enforcement": {
        "name": "MFA Enforcement",
        "description": "Verifies that a privileged synthetic account with MFA enrolled cannot obtain a "
                       "session with a password alone.",
    },
}

DEFAULT_CHECK_ORDER = [c.value for c in CheckId]


@dataclass(frozen=True)
class VulnDef:
    key: str
    name: str
    severity: str  # critical | high | medium | low | info
    cwe: str
    owasp: str
    description: str
    impact: str
    remediation: str


_V = VulnDef
VULNS: dict[str, VulnDef] = {v.key: v for v in [
    _V("NO_ACCOUNT_LOCKOUT", "Missing Account Lockout", "high", "CWE-307", f"{A07} · WSTG-ATHN-03",
       "The login endpoint accepted the correct password after repeated consecutive failures. No lockout or "
       "equivalent defence was triggered.",
       "Attackers can make unlimited password guesses against a single account (online brute force).",
       "Lock or step-up the account after a small number of consecutive failures (e.g. 5), with a time-based "
       "unlock, user notification and an admin unlock path. Combine with rate limiting to avoid lockout-based DoS."),
    _V("NO_RATE_LIMITING", "Missing Rate Limiting on Login", "high", "CWE-770", f"{A07} · WSTG-ATHN-03",
       "A burst of login requests from a single client was processed without any HTTP 429 response.",
       "Enables high-volume credential stuffing and password spraying, and resource exhaustion.",
       "Apply per-IP and per-account rate limits on authentication endpoints and return 429 with Retry-After. "
       "Enforce limits at the edge (reverse proxy/WAF) and in the application."),
    _V("NO_THROTTLING", "No Progressive Login Throttling", "low", "CWE-799", f"{A07} · WSTG-ATHN-03",
       "Response times did not increase across consecutive failed logins for the same account.",
       "Automated guessing runs at full speed for every attempt below the lockout threshold.",
       "Add an exponential back-off delay per account/IP after each failure, capped to a sensible maximum."),
    _V("NO_CAPTCHA", "No Challenge After Repeated Failures", "low", "CWE-799", f"{A07} · WSTG-ATHN-03",
       "Repeated failed logins never triggered a CAPTCHA or other human-interaction challenge.",
       "Bots can keep attempting logins without additional friction.",
       "Present a CAPTCHA or proof-of-work challenge after a few failures, alongside rate limiting and lockout."),
    _V("USER_ENUMERATION_MESSAGES", "Username Enumeration via Error Responses", "medium", "CWE-204",
       f"{A07} · WSTG-IDNT-04",
       "The login endpoint returns different status codes or messages for unknown usernames and wrong passwords.",
       "Attackers can build a list of valid usernames, making targeted guessing and phishing far easier.",
       "Return one generic message (\"Invalid username or password\") and the same status code for every "
       "authentication failure."),
    _V("USER_ENUMERATION_TIMING", "Username Enumeration via Response Timing", "medium", "CWE-208",
       f"{A07} · WSTG-IDNT-04",
       "Login attempts for an existing username take measurably longer than for a non-existent username, "
       "because the password hash is only computed for real accounts.",
       "Valid usernames can be identified from response timing even when error messages are generic.",
       "Perform the same password-hashing work for unknown users (dummy hash) and use constant-time comparison."),
    _V("VERBOSE_ERRORS", "Verbose Error Messages Expose Internals", "medium", "CWE-209", f"{A05} · WSTG-ERRH-01",
       "A malformed authentication request produced an HTTP 500 response containing a stack trace and "
       "internal configuration details.",
       "Leaks file paths, code, database hosts and queries that help attackers plan further attacks.",
       "Validate input and return a generic 400 error. Disable debug output in production and log details "
       "server-side only."),
    _V("SESSION_FIXATION", "Session Fixation", "high", "CWE-384", f"{A07} · WSTG-SESS-03",
       "The server accepted a client-supplied session identifier and kept it after successful authentication.",
       "An attacker who plants a known session ID in a victim's browser can hijack the session after login.",
       "Always issue a new, server-generated session ID on login and privilege change; ignore unknown IDs."),
    _V("PREDICTABLE_SESSION_ID", "Predictable Session Identifiers", "high", "CWE-330", f"{A07} · WSTG-SESS-01",
       "Session identifiers are short and/or sequential, so other users' IDs can be guessed.",
       "Attackers can hijack sessions by guessing valid identifiers.",
       "Generate session IDs with a CSPRNG and at least 128 bits of entropy (e.g. secrets.token_urlsafe(32))."),
    _V("NO_SERVER_LOGOUT", "Session Not Invalidated on Logout", "medium", "CWE-613", f"{A07} · WSTG-SESS-06",
       "After logout, the previous session ID still granted access to a protected resource.",
       "Stolen or cached session tokens remain usable after the user signs out.",
       "Invalidate the session server-side on logout and expire it on the client."),
    _V("LONG_SESSION_LIFETIME", "Excessive Session Lifetime", "low", "CWE-613", f"{A07} · WSTG-SESS-07",
       "Authenticated sessions remain valid for more than 24 hours.",
       "Increases the window in which a stolen session can be abused.",
       "Use idle and absolute timeouts appropriate to the risk (e.g. 15–30 min idle, 8–12 h absolute)."),
    _V("COOKIE_NO_HTTPONLY", "Session Cookie Without HttpOnly", "medium", "CWE-1004", f"{A05} · WSTG-SESS-02",
       "The session cookie is not marked HttpOnly.",
       "Any XSS flaw can read and exfiltrate the session cookie via JavaScript.",
       "Set the HttpOnly attribute on all session cookies."),
    _V("COOKIE_NO_SECURE", "Session Cookie Without Secure Flag", "medium", "CWE-614", f"{A05} · WSTG-SESS-02",
       "The session cookie is not marked Secure.",
       "The cookie can be sent over plain HTTP and intercepted on the network.",
       "Set the Secure attribute and serve the application over HTTPS only."),
    _V("COOKIE_NO_SAMESITE", "Session Cookie Without SameSite", "low", "CWE-1275", f"{A05} · WSTG-SESS-02",
       "The session cookie has no SameSite attribute.",
       "Cross-site requests carry the session cookie, increasing CSRF exposure.",
       "Set SameSite=Strict (or Lax where cross-site navigation is required)."),
    _V("MISSING_CSP", "Missing Content-Security-Policy", "medium", "CWE-693", f"{A05} · WSTG-CONF-12",
       "Authentication responses do not include a Content-Security-Policy header.",
       "No browser-enforced defence-in-depth against XSS and content injection on the login page.",
       "Add a restrictive CSP, e.g. default-src 'self'; frame-ancestors 'none'; form-action 'self'."),
    _V("MISSING_XFO", "Clickjacking Protection Missing", "medium", "CWE-1021", f"{A05} · WSTG-CLNT-09",
       "Neither X-Frame-Options nor CSP frame-ancestors is set on the login page.",
       "The login form can be framed by a malicious site to trick users into interacting with it.",
       "Send X-Frame-Options: DENY and CSP frame-ancestors 'none'."),
    _V("MISSING_XCTO", "Missing X-Content-Type-Options", "low", "CWE-693", f"{A05} · WSTG-CONF-07",
       "Responses do not include X-Content-Type-Options: nosniff.",
       "Browsers may MIME-sniff responses, enabling some content-injection attacks.",
       "Send X-Content-Type-Options: nosniff on all responses."),
    _V("MISSING_HSTS", "Missing Strict-Transport-Security", "medium", "CWE-319", f"{A05} · WSTG-CONF-07",
       "Responses do not include an HSTS header.",
       "Users can be downgraded to HTTP and have credentials intercepted.",
       "Send Strict-Transport-Security: max-age=31536000; includeSubDomains over HTTPS."),
    _V("MISSING_REFERRER_POLICY", "Missing Referrer-Policy", "low", "CWE-200", f"{A05} · WSTG-CONF-07",
       "Responses do not set a Referrer-Policy.",
       "URLs (which may contain tokens) can leak to third parties via the Referer header.",
       "Send Referrer-Policy: no-referrer or strict-origin-when-cross-origin."),
    _V("AUTH_CACHEABLE", "Authentication Responses Cacheable", "low", "CWE-525", f"{A07} · WSTG-ATHN-06",
       "Authentication responses do not include Cache-Control: no-store.",
       "Sensitive authentication data may be stored by browsers or intermediate caches.",
       "Send Cache-Control: no-store on all authentication responses."),
    _V("TECH_DISCLOSURE", "Technology Disclosure in Headers", "info", "CWE-200", f"{A05} · WSTG-INFO-02",
       "Server and X-Powered-By headers reveal software names and versions.",
       "Helps attackers fingerprint the stack and look up known vulnerabilities.",
       "Remove or genericise Server and X-Powered-By headers."),
    _V("MFA_NOT_ENFORCED", "MFA Not Enforced for Privileged Account", "high", "CWE-308",
       f"{A07} · ASVS V2.8",
       "A privileged account with MFA enrolled received a full session after password verification only.",
       "A single stolen password is enough to take over an administrative account.",
       "Require a second factor before issuing a session for MFA-enrolled and privileged accounts."),
]}

SEVERITY_WEIGHTS = {"critical": 25, "high": 15, "medium": 8, "low": 3, "info": 0}
SEVERITY_ORDER = ["critical", "high", "medium", "low", "info"]


def compute_score(severities: list[str]) -> int:
    return max(0, 100 - sum(SEVERITY_WEIGHTS.get(s, 0) for s in severities))
