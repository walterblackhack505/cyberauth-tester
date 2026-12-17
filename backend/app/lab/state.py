"""In-memory lab state, isolated per (profile, namespace).

Every assessment runs in its own namespace so concurrent use of the
playground and the tester never influence each other.
"""
from __future__ import annotations

import hashlib
import hmac
import itertools
import random
import secrets
import time
from collections import deque
from dataclasses import dataclass, field


@dataclass
class Session:
    session_id: str
    username: str
    created_at: float
    expires_at: float
    active: bool = True


@dataclass
class Challenge:
    challenge_id: str
    username: str
    answer: str
    expires_at: float


@dataclass
class NamespaceState:
    request_log: dict[str, deque] = field(default_factory=dict)  # client -> timestamps
    failures: dict[str, int] = field(default_factory=dict)  # username -> consecutive failures
    locked_until: dict[str, float] = field(default_factory=dict)
    sessions: dict[str, Session] = field(default_factory=dict)
    captchas: dict[str, Challenge] = field(default_factory=dict)
    mfa: dict[str, Challenge] = field(default_factory=dict)
    weak_counter: itertools.count = field(default_factory=lambda: itertools.count(1001))


_MFA_SECRET = secrets.token_bytes(32)


class LabState:
    def __init__(self) -> None:
        self._ns: dict[tuple[str, str], NamespaceState] = {}

    def ns(self, profile: str, namespace: str) -> NamespaceState:
        key = (profile, namespace)
        if key not in self._ns:
            self._ns[key] = NamespaceState()
        return self._ns[key]

    def reset(self, profile: str | None = None, namespace: str | None = None) -> int:
        keys = [
            k for k in self._ns
            if (profile is None or k[0] == profile) and (namespace is None or k[1] == namespace)
        ]
        for k in keys:
            del self._ns[k]
        return len(keys)

    # -- rate limiting ----------------------------------------------------
    def hit_rate_limit(self, st: NamespaceState, client: str, limit: int, window: int) -> tuple[bool, int]:
        now = time.monotonic()
        q = st.request_log.setdefault(client, deque())
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            retry_after = max(1, int(window - (now - q[0])) + 1)
            return True, retry_after
        q.append(now)
        return False, 0

    # -- captcha (simulated arithmetic) ----------------------------------
    def new_captcha(self, st: NamespaceState, username: str) -> tuple[str, str]:
        a, b = random.randint(2, 9), random.randint(2, 9)
        cid = secrets.token_urlsafe(12)
        st.captchas[cid] = Challenge(cid, username.lower(), str(a + b), time.monotonic() + 120)
        return cid, f"{a} + {b}"

    def check_captcha(self, st: NamespaceState, cid: str | None, answer: str | None) -> bool:
        if not cid or answer is None:
            return False
        ch = st.captchas.pop(cid, None)  # single use
        return bool(ch and ch.expires_at > time.monotonic() and hmac.compare_digest(ch.answer, str(answer).strip()))

    # -- MFA (simulated authenticator) -----------------------------------
    @staticmethod
    def mfa_code_for(challenge_id: str) -> str:
        digest = hmac.new(_MFA_SECRET, challenge_id.encode(), hashlib.sha256).digest()
        return f"{int.from_bytes(digest[:4], 'big') % 1_000_000:06d}"

    def new_mfa(self, st: NamespaceState, username: str) -> str:
        cid = secrets.token_urlsafe(16)
        st.mfa[cid] = Challenge(cid, username, self.mfa_code_for(cid), time.monotonic() + 300)
        return cid

    def verify_mfa(self, st: NamespaceState, cid: str, code: str) -> str | None:
        ch = st.mfa.get(cid)
        if not ch or ch.expires_at < time.monotonic():
            st.mfa.pop(cid, None)
            return None
        if hmac.compare_digest(ch.answer, str(code).strip()):
            st.mfa.pop(cid, None)
            return ch.username
        return None

    # -- sessions ---------------------------------------------------------
    def create_session(
        self, st: NamespaceState, username: str, ttl_minutes: int, *, secure_ids: bool, reuse_id: str | None
    ) -> Session:
        if reuse_id:  # vulnerable: accept client-supplied id (session fixation)
            sid = reuse_id
        elif secure_ids:
            sid = secrets.token_urlsafe(32)
        else:  # vulnerable: sequential, predictable id
            sid = f"sess{next(st.weak_counter)}"
        now = time.time()
        sess = Session(sid, username, now, now + ttl_minutes * 60)
        st.sessions[sid] = sess
        return sess

    def get_session(self, st: NamespaceState, sid: str | None) -> Session | None:
        if not sid:
            return None
        s = st.sessions.get(sid)
        if s and s.active and s.expires_at > time.time():
            return s
        return None


lab_state = LabState()
