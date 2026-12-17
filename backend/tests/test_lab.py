"""Behaviour of the in-process authentication lab."""
import asyncio

import httpx
import pytest

from app.lab.app import NAMESPACE_HEADER, SESSION_COOKIE, get_lab_app
from app.lab.state import lab_state


def call(method, path, ns="pytest", **kw):
    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=get_lab_app()),
                                     base_url="http://lab.internal",
                                     headers={NAMESPACE_HEADER: ns}) as c:
            return await c.request(method, path, **kw)
    return asyncio.run(go())


def login(profile, user, pw, ns="pytest", **extra):
    return call("POST", f"/{profile}/login", ns=ns, json={"username": user, "password": pw, **extra})


@pytest.fixture(autouse=True)
def reset_lab():
    lab_state.reset()
    yield
    lab_state.reset()


def test_correct_login_issues_secure_cookie_on_hardened():
    r = login("hardened", "alice.test", "Lab-Alice#2026")
    assert r.status_code == 200
    raw = r.headers["set-cookie"]
    assert raw.startswith(f"{SESSION_COOKIE}=")
    assert "HttpOnly" in raw and "Secure" in raw and "SameSite=strict" in raw


def test_generic_error_on_hardened_but_specific_on_vulnerable():
    a = login("hardened", "nobody", "x").json()
    b = login("hardened", "alice.test", "x").json()
    assert a["message"] == b["message"] == "Invalid username or password."
    assert login("vulnerable", "nobody", "x").status_code == 404
    assert "Incorrect password" in login("vulnerable", "alice.test", "x").json()["message"]


def test_lockout_after_threshold():
    statuses = [login("hardened", "bob.test", f"wrong-{i}").status_code for i in range(6)]
    assert statuses[-1] == 423
    assert login("hardened", "bob.test", "Lab-Bob#2026").status_code == 423


def test_captcha_required_then_solvable():
    for i in range(3):
        login("hardened", "alice.test", f"wrong-{i}")
    r = login("hardened", "alice.test", "Lab-Alice#2026")
    assert r.json()["error"] == "captcha_required"
    ch = call("GET", "/hardened/captcha?username=alice.test").json()
    a, b = (int(x) for x in ch["question"].removeprefix("What is ").rstrip("?").split(" + "))
    ok = login("hardened", "alice.test", "Lab-Alice#2026", captcha_id=ch["captcha_id"], captcha_answer=str(a + b))
    assert ok.status_code == 200


def test_rate_limit_returns_429_with_retry_after():
    codes = [login("hardened", f"u{i}", "x").status_code for i in range(11)]
    assert codes[-1] == 429
    r = login("hardened", "u99", "x")
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_namespaces_are_isolated():
    for i in range(11):
        login("hardened", f"u{i}", "x", ns="one")
    assert login("hardened", "u1", "x", ns="one").status_code == 429
    assert login("hardened", "u1", "x", ns="two").status_code == 401


def test_malformed_request_handling():
    assert call("POST", "/hardened/login", json={"username": "a"}).status_code == 400
    r = call("POST", "/vulnerable/login", json={"username": "a"})
    assert r.status_code == 500 and "Traceback" in r.text


def test_mfa_flow():
    r = login("hardened", "carol.admin", "Lab-Carol#2026").json()
    assert r["mfa_required"] and "set-cookie" not in r
    code = call("GET", f"/hardened/mfa/simulator/{r['challenge_id']}").json()["code"]
    bad = call("POST", "/hardened/mfa/verify", json={"challenge_id": r["challenge_id"], "code": "000000" if code != "000000" else "111111"})
    assert bad.status_code == 401
    good = call("POST", "/hardened/mfa/verify", json={"challenge_id": r["challenge_id"], "code": code})
    assert good.status_code == 200 and SESSION_COOKIE in good.headers["set-cookie"]


def test_vulnerable_session_fixation_and_logout():
    r = call("POST", "/vulnerable/login", json={"username": "alice.test", "password": "Lab-Alice#2026"},
             headers={"Cookie": f"{SESSION_COOKIE}=attacker123"})
    assert f"{SESSION_COOKIE}=attacker123" in r.headers["set-cookie"]
    cookie = {"Cookie": f"{SESSION_COOKIE}=attacker123"}
    call("POST", "/vulnerable/logout", headers=cookie)
    assert call("GET", "/vulnerable/me", headers=cookie).status_code == 200


def test_hardened_logout_invalidates_session():
    r = login("hardened", "alice.test", "Lab-Alice#2026")
    sid = r.headers["set-cookie"].split(";")[0].split("=", 1)[1]
    cookie = {"Cookie": f"{SESSION_COOKIE}={sid}"}
    assert call("GET", "/hardened/me", headers=cookie).status_code == 200
    call("POST", "/hardened/logout", headers=cookie)
    assert call("GET", "/hardened/me", headers=cookie).status_code == 401


def test_unknown_profile_404():
    assert login("does-not-exist", "a", "b").status_code == 404
