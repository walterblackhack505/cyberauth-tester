from __future__ import annotations

import re
import time
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import LAB_INTERNAL_BASE_URL
from ..db import get_db
from ..lab.accounts import FIXED_WRONG_PASSWORDS, SYNTHETIC_ACCOUNTS
from ..lab.app import NAMESPACE_HEADER, SESSION_COOKIE, get_lab_app
from ..lab.profiles import BUILTIN_BY_SLUG, LabConfig
from ..lab.state import lab_state
from ..models import LabProfile
from ..schemas import PlaygroundRequest, PlaygroundResponse, ProfileCreate, ProfileOut, ProfileUpdate
from ..services import profile_out
from ..tester.engine import ensure_internal_target

router = APIRouter(prefix="/api/lab", tags=["lab"])

PLAYGROUND_NS = "playground"
# Per-profile cookie jar for the interactive playground (lab sessions only).
_playground_sessions: dict[str, str] = {}


def _get_profile(db: Session, profile_id: int) -> LabProfile:
    p = db.get(LabProfile, profile_id)
    if p is None:
        raise HTTPException(404, "Profile not found")
    return p


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "profile"
    return s


@router.get("/profiles", response_model=list[ProfileOut])
def list_profiles(db: Session = Depends(get_db)):
    return [profile_out(p) for p in db.query(LabProfile).order_by(LabProfile.id).all()]


@router.get("/profiles/{profile_id}", response_model=ProfileOut)
def get_profile(profile_id: int, db: Session = Depends(get_db)):
    return profile_out(_get_profile(db, profile_id))


@router.post("/profiles", response_model=ProfileOut, status_code=201)
def create_profile(body: ProfileCreate, db: Session = Depends(get_db)):
    if db.query(LabProfile).count() >= 20:
        raise HTTPException(400, "Profile limit (20) reached")
    if body.config is not None:
        cfg = body.config
    elif body.base_profile_id:
        cfg = LabConfig.model_validate(_get_profile(db, body.base_profile_id).config)
    else:
        cfg = LabConfig()
    base, slug, i = _slugify(body.name), _slugify(body.name), 2
    while db.query(LabProfile).filter(LabProfile.slug == slug).first():
        slug = f"{base}-{i}"
        i += 1
    p = LabProfile(slug=slug, name=body.name, description=body.description, config=cfg.model_dump(), is_builtin=False)
    db.add(p)
    db.commit()
    db.refresh(p)
    return profile_out(p)


@router.put("/profiles/{profile_id}", response_model=ProfileOut)
def update_profile(profile_id: int, body: ProfileUpdate, db: Session = Depends(get_db)):
    p = _get_profile(db, profile_id)
    if body.name is not None:
        p.name = body.name
    if body.description is not None:
        p.description = body.description
    if body.config is not None:
        p.config = body.config.model_dump()
        lab_state.reset(p.slug)
    db.commit()
    db.refresh(p)
    return profile_out(p)


@router.post("/profiles/{profile_id}/restore-defaults", response_model=ProfileOut)
def restore_defaults(profile_id: int, db: Session = Depends(get_db)):
    p = _get_profile(db, profile_id)
    preset = BUILTIN_BY_SLUG.get(p.slug)
    if not p.is_builtin or preset is None:
        raise HTTPException(400, "Only built-in profiles have defaults")
    p.name, p.description, p.config = preset["name"], preset["description"], preset["config"].model_dump()
    lab_state.reset(p.slug)
    db.commit()
    db.refresh(p)
    return profile_out(p)


@router.delete("/profiles/{profile_id}", status_code=204)
def delete_profile(profile_id: int, db: Session = Depends(get_db)):
    p = _get_profile(db, profile_id)
    if p.is_builtin:
        raise HTTPException(400, "Built-in profiles cannot be deleted")
    lab_state.reset(p.slug)
    db.delete(p)
    db.commit()


@router.post("/reset-state")
def reset_state():
    _playground_sessions.clear()
    return {"cleared_namespaces": lab_state.reset()}


@router.get("/accounts")
def accounts():
    return {
        "accounts": [
            {"username": a.username, "password": a.password, "role": a.role,
             "mfa_enrolled": a.mfa_enrolled, "display_name": a.display_name}
            for a in SYNTHETIC_ACCOUNTS
        ],
        "fixed_wrong_password_pattern": f"{FIXED_WRONG_PASSWORDS[0]} … {FIXED_WRONG_PASSWORDS[-1]}",
        "note": "Synthetic, lab-only identities. They do not exist outside this application.",
    }


@router.post("/profiles/{profile_id}/playground", response_model=PlaygroundResponse)
async def playground(profile_id: int, body: PlaygroundRequest, db: Session = Depends(get_db)):
    """Send a single request to the in-process lab and return the raw response.

    The action set is fixed; no path or URL from the client is ever used.
    """
    p = _get_profile(db, profile_id)
    slug = p.slug
    cookies = {SESSION_COOKIE: _playground_sessions[slug]} if slug in _playground_sessions else {}
    json_body = None
    method, path = "POST", "/login"
    a = body.action
    if a == "login":
        if not body.username or not body.password:
            raise HTTPException(422, "username and password are required")
        json_body = {"username": body.username, "password": body.password}
        if body.captcha_id:
            json_body |= {"captcha_id": body.captcha_id, "captcha_answer": body.captcha_answer or ""}
        label = f"POST /{slug}/login (user={body.username})"
    elif a == "login_page":
        method, path, label = "GET", "/login", f"GET /{slug}/login"
    elif a == "captcha":
        method, path, label = "GET", f"/captcha?username={quote(body.username or '', safe='')}", f"GET /{slug}/captcha"
    elif a == "mfa_simulator":
        if not body.challenge_id:
            raise HTTPException(422, "challenge_id is required")
        method, path, label = "GET", f"/mfa/simulator/{body.challenge_id}", f"GET /{slug}/mfa/simulator/…"
    elif a == "mfa_verify":
        if not body.challenge_id or not body.code:
            raise HTTPException(422, "challenge_id and code are required")
        path, json_body, label = "/mfa/verify", {"challenge_id": body.challenge_id, "code": body.code}, f"POST /{slug}/mfa/verify"
    elif a == "me":
        method, path, label = "GET", "/me", f"GET /{slug}/me"
    else:  # logout
        path, label = "/logout", f"POST /{slug}/logout"

    url = ensure_internal_target(f"{LAB_INTERNAL_BASE_URL}/{slug}{path}")
    headers = {NAMESPACE_HEADER: PLAYGROUND_NS}
    if cookies:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=get_lab_app(), client=("127.0.0.1", 50001))) as client:
        t0 = time.perf_counter()
        resp = await client.request(method, url, json=json_body, headers=headers)
        elapsed = (time.perf_counter() - t0) * 1000

    session_cookie = None
    for raw in resp.headers.get_list("set-cookie"):
        if raw.startswith(f"{SESSION_COOKIE}="):
            value = raw.split(";", 1)[0].split("=", 1)[1].strip('"')
            if value and "max-age=0" not in raw.lower():
                _playground_sessions[slug] = value
            else:
                _playground_sessions.pop(slug, None)
            session_cookie = raw
    try:
        out_body = resp.json()
    except ValueError:
        out_body = resp.text[:4000]
    return PlaygroundResponse(request=label, status_code=resp.status_code, elapsed_ms=round(elapsed, 2),
                              headers={k: v for k, v in resp.headers.items() if k != "set-cookie"},
                              body=out_body, session_cookie=session_cookie)
