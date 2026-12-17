"""The isolated authentication laboratory.

This is a separate ASGI application that is **never mounted on a network
listener**. The tester and the Security Lab playground reach it exclusively
through an in-process `httpx.ASGITransport`, so the intentionally vulnerable
configurations can never be exposed publicly.

Routes (per profile slug):
    GET  /{profile}/login                 login page (HTML)
    POST /{profile}/login                 JSON login
    GET  /{profile}/captcha?username=     simulated CAPTCHA challenge
    POST /{profile}/mfa/verify            submit simulated MFA code
    GET  /{profile}/mfa/simulator/{cid}   simulated authenticator app
    GET  /{profile}/me                    session-protected resource
    POST /{profile}/logout
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response

from ..db import SessionLocal, get_engine
from ..models import LabProfile
from .accounts import get_account_store
from .profiles import LabConfig
from .state import NamespaceState, lab_state

SESSION_COOKIE = "lab_session"
NAMESPACE_HEADER = "x-lab-namespace"
MAX_FIELD_LEN = 128


def load_profile_config(slug: str) -> LabConfig | None:
    get_engine()
    with SessionLocal() as db:
        prof = db.query(LabProfile).filter(LabProfile.slug == slug).one_or_none()
        return LabConfig.model_validate(prof.config) if prof else None


def _apply_headers(resp: Response, cfg: LabConfig, *, auth: bool = True) -> Response:
    if cfg.security_headers:
        resp.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; form-action 'self'"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        resp.headers["Referrer-Policy"] = "no-referrer"
        if auth:
            resp.headers["Cache-Control"] = "no-store"
    else:
        resp.headers["X-Powered-By"] = "LabAuth/0.9 (PHP/5.6.40)"
        resp.headers["Server"] = "Apache/2.2.15 (CentOS)"
    return resp


def _json(cfg: LabConfig, status: int, body: dict[str, Any], **headers: str) -> JSONResponse:
    resp = JSONResponse(body, status_code=status, headers=headers or None)
    return _apply_headers(resp, cfg)  # type: ignore[return-value]


def _set_session_cookie(resp: Response, cfg: LabConfig, session_id: str) -> None:
    if cfg.secure_cookies:
        resp.set_cookie(
            SESSION_COOKIE, session_id, max_age=cfg.session_ttl_minutes * 60,
            httponly=True, secure=True, samesite="strict", path="/",
        )
    else:
        resp.set_cookie(SESSION_COOKIE, session_id, path="/", samesite=None)


def _verbose_error(detail: str) -> PlainTextResponse:
    # Simulated framework debug page (the kind of leak CWE-209 describes).
    body = (
        "Traceback (most recent call last):\n"
        '  File "/srv/labauth/handlers/login.py", line 88, in login\n'
        "    user = USERS[payload[\"username\"]]\n"
        f"{detail}\n\n"
        "-- debug --\n"
        "DB_DSN=postgres://labauth@10.0.3.12:5432/auth\n"
        "QUERY: SELECT id, pw_hash FROM users WHERE username = $1\n"
    )
    return PlainTextResponse(body, status_code=500)


def create_lab_app() -> FastAPI:
    app = FastAPI(title="CyberAuth Lab (in-process only)", docs_url=None, redoc_url=None, openapi_url=None)
    accounts = get_account_store()

    def ctx(request: Request, profile: str) -> tuple[LabConfig | None, NamespaceState]:
        cfg = load_profile_config(profile)
        ns = request.headers.get(NAMESPACE_HEADER, "default")[:64]
        return cfg, lab_state.ns(profile, ns)

    def not_found() -> JSONResponse:
        return JSONResponse({"error": "unknown_profile"}, status_code=404)

    @app.get("/{profile}/login")
    async def login_page(request: Request, profile: str):
        cfg, _ = ctx(request, profile)
        if cfg is None:
            return not_found()
        html = (
            "<!doctype html><html><head><title>Lab Login</title></head><body>"
            f"<h1>CyberAuth Lab &mdash; {profile}</h1>"
            "<form method='post'><input name='username'><input name='password' type='password'>"
            "<button>Sign in</button></form></body></html>"
        )
        return _apply_headers(HTMLResponse(html), cfg)

    @app.post("/{profile}/login")
    async def login(request: Request, profile: str):
        cfg, st = ctx(request, profile)
        if cfg is None:
            return not_found()

        # 1. Rate limiting (per client)
        if cfg.rate_limit_enabled:
            client = request.client.host if request.client else "unknown"
            limited, retry = lab_state.hit_rate_limit(st, client, cfg.rate_limit_requests, cfg.rate_limit_window_seconds)
            if limited:
                return _json(cfg, 429, {"ok": False, "error": "rate_limited", "message": "Too many requests."},
                             **{"Retry-After": str(retry)})

        # 2. Input validation
        raw = await request.body()
        try:
            payload = json.loads(raw or b"{}")
        except ValueError:
            payload = None
        username = payload.get("username") if isinstance(payload, dict) else None
        password = payload.get("password") if isinstance(payload, dict) else None
        if (
            not isinstance(username, str) or not isinstance(password, str)
            or not username or not password
            or len(username) > MAX_FIELD_LEN or len(password) > MAX_FIELD_LEN
        ):
            if cfg.suppress_debug_errors:
                return _json(cfg, 400, {"ok": False, "error": "invalid_request", "message": "Invalid request."})
            missing = "username" if not isinstance(username, str) or not username else "password"
            return _apply_headers(_verbose_error(f"KeyError: '{missing}'"), cfg)

        uname = username.strip().lower()

        # 3. Account lockout
        if cfg.lockout_enabled:
            until = st.locked_until.get(uname, 0.0)
            if until > time.monotonic():
                return _json(cfg, 423, {"ok": False, "error": "account_locked",
                                        "message": "Account temporarily locked."})
            if until:
                st.locked_until.pop(uname, None)
                st.failures[uname] = 0

        prior_failures = st.failures.get(uname, 0)

        def register_failure() -> None:
            st.failures[uname] = st.failures.get(uname, 0) + 1
            if cfg.lockout_enabled and st.failures[uname] >= cfg.lockout_threshold:
                st.locked_until[uname] = time.monotonic() + cfg.lockout_duration_seconds

        # 4. CAPTCHA simulation
        if cfg.captcha_enabled and prior_failures >= cfg.captcha_after_failures:
            if not lab_state.check_captcha(st, payload.get("captcha_id"), payload.get("captcha_answer")):
                register_failure()
                return _json(cfg, 401, {"ok": False, "error": "captcha_required",
                                        "message": "Complete the CAPTCHA challenge.",
                                        "captcha_url": f"/{profile}/captcha?username={uname}"})

        # 5. Progressive throttling
        if cfg.throttling_enabled and prior_failures > 0:
            delay = min(cfg.throttle_max_delay_ms, cfg.throttle_base_delay_ms * 2 ** (prior_failures - 1))
            await asyncio.sleep(delay / 1000)

        # 6. Credential verification
        account = accounts.get(uname)
        if account is None:
            if cfg.constant_time_user_lookup:
                await asyncio.to_thread(accounts.burn_dummy, password)
            register_failure()
            if cfg.generic_error_messages:
                return _json(cfg, 401, {"ok": False, "error": "invalid_credentials",
                                        "message": "Invalid username or password."})
            return _json(cfg, 404, {"ok": False, "error": "user_not_found",
                                    "message": f"User '{uname}' does not exist."})

        valid = await asyncio.to_thread(accounts.verify, uname, password)
        if not valid:
            register_failure()
            if cfg.generic_error_messages:
                return _json(cfg, 401, {"ok": False, "error": "invalid_credentials",
                                        "message": "Invalid username or password."})
            return _json(cfg, 401, {"ok": False, "error": "wrong_password",
                                    "message": f"Incorrect password for '{uname}'.",
                                    "failed_attempts": st.failures[uname]})

        st.failures[uname] = 0

        # 7. MFA simulation
        if cfg.mfa_enabled and account.mfa_enrolled:
            cid = lab_state.new_mfa(st, uname)
            return _json(cfg, 200, {"ok": True, "mfa_required": True, "challenge_id": cid,
                                    "simulator_url": f"/{profile}/mfa/simulator/{cid}"})

        return _issue_session(request, cfg, st, uname)

    def _issue_session(request: Request, cfg: LabConfig, st: NamespaceState, uname: str) -> Response:
        client_sid = request.cookies.get(SESSION_COOKIE)
        sess = lab_state.create_session(
            st, uname, cfg.session_ttl_minutes,
            secure_ids=cfg.session_rotation,
            reuse_id=None if cfg.session_rotation else client_sid,
        )
        resp = _json(cfg, 200, {"ok": True, "user": uname, "message": "Authenticated."})
        _set_session_cookie(resp, cfg, sess.session_id)
        return resp

    @app.get("/{profile}/captcha")
    async def captcha(request: Request, profile: str, username: str = ""):
        cfg, st = ctx(request, profile)
        if cfg is None:
            return not_found()
        cid, question = lab_state.new_captcha(st, username[:MAX_FIELD_LEN])
        return _json(cfg, 200, {"captcha_id": cid, "question": f"What is {question}?", "simulated": True})

    @app.post("/{profile}/mfa/verify")
    async def mfa_verify(request: Request, profile: str):
        cfg, st = ctx(request, profile)
        if cfg is None:
            return not_found()
        try:
            payload = json.loads(await request.body() or b"{}")
        except ValueError:
            payload = {}
        cid = str(payload.get("challenge_id", ""))[:64]
        code = str(payload.get("code", ""))[:12]
        uname = lab_state.verify_mfa(st, cid, code)
        if not uname:
            return _json(cfg, 401, {"ok": False, "error": "mfa_invalid", "message": "Invalid or expired code."})
        return _issue_session(request, cfg, st, uname)

    @app.get("/{profile}/mfa/simulator/{challenge_id}")
    async def mfa_simulator(request: Request, profile: str, challenge_id: str):
        cfg, st = ctx(request, profile)
        if cfg is None:
            return not_found()
        if challenge_id not in st.mfa:
            return _json(cfg, 404, {"error": "unknown_challenge"})
        return _json(cfg, 200, {"code": lab_state.mfa_code_for(challenge_id), "simulated_authenticator": True})

    @app.get("/{profile}/me")
    async def me(request: Request, profile: str):
        cfg, st = ctx(request, profile)
        if cfg is None:
            return not_found()
        sess = lab_state.get_session(st, request.cookies.get(SESSION_COOKIE))
        if not sess:
            return _json(cfg, 401, {"ok": False, "error": "unauthenticated"})
        acc = accounts.get(sess.username)
        return _json(cfg, 200, {
            "ok": True, "user": sess.username, "role": acc.role if acc else "user",
            "expires_in_seconds": int(sess.expires_at - time.time()),
        })

    @app.post("/{profile}/logout")
    async def logout(request: Request, profile: str):
        cfg, st = ctx(request, profile)
        if cfg is None:
            return not_found()
        sid = request.cookies.get(SESSION_COOKIE)
        if cfg.server_side_logout and sid and sid in st.sessions:
            st.sessions[sid].active = False
        resp = _json(cfg, 200, {"ok": True, "message": "Logged out."})
        resp.delete_cookie(SESSION_COOKIE, path="/")
        return resp

    return app


_lab_app: FastAPI | None = None


def get_lab_app() -> FastAPI:
    global _lab_app
    if _lab_app is None:
        _lab_app = create_lab_app()
    return _lab_app
