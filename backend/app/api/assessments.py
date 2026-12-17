from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..lab.profiles import LabConfig
from ..models import Assessment, Finding, LabProfile, TestEvent
from ..reports.builder import build_report
from ..reports.pdf import render_pdf
from ..schemas import (
    AssessmentCreate,
    AssessmentDetail,
    AssessmentSummary,
    EventOut,
    EventPage,
    FindingWithAssessment,
    Paginated,
)
from ..services import assessment_summary, get_run_settings, run_limits_from_settings
from ..tester.catalog import CHECKS, DEFAULT_CHECK_ORDER, SEVERITY_ORDER
from ..tester.runner import ConcurrencyLimit, run_manager

router = APIRouter(prefix="/api", tags=["assessments"])


def _get(db: Session, assessment_id: int) -> Assessment:
    a = db.get(Assessment, assessment_id, options=[selectinload(Assessment.findings),
                                                   selectinload(Assessment.check_results)])
    if a is None:
        raise HTTPException(404, "Assessment not found")
    return a


@router.get("/checks")
def list_checks():
    return [{"id": cid, **CHECKS[cid]} for cid in DEFAULT_CHECK_ORDER]


@router.post("/assessments", response_model=AssessmentSummary, status_code=201)
async def create_assessment(body: AssessmentCreate, db: Session = Depends(get_db)):
    profile = db.get(LabProfile, body.profile_id)
    if profile is None:
        raise HTTPException(404, "Lab profile not found")
    try:
        run_manager.ensure_capacity()
    except ConcurrencyLimit as e:
        raise HTTPException(409, str(e)) from e
    checks = [c.value for c in body.checks]
    checks = [c for c in DEFAULT_CHECK_ORDER if c in checks]  # canonical order
    limits = run_limits_from_settings(get_run_settings(db))
    name = (body.name or "").strip() or f"{profile.name} assessment {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    a = Assessment(name=name, profile_id=profile.id, profile_slug=profile.slug, profile_name=profile.name,
                   profile_snapshot=LabConfig.model_validate(profile.config).model_dump(),
                   checks=checks, limits=limits.__dict__, status="queued")
    db.add(a)
    db.commit()
    db.refresh(a)
    try:
        run_manager.start(a.id)
    except ConcurrencyLimit as e:
        db.delete(a)
        db.commit()
        raise HTTPException(409, str(e)) from e
    return assessment_summary(a)


@router.get("/assessments", response_model=Paginated)
def list_assessments(
    db: Session = Depends(get_db),
    search: str | None = Query(None, max_length=100),
    status: Literal["queued", "running", "completed", "stopped", "failed"] | None = None,
    profile_id: int | None = Query(None, ge=1),
    sort: Literal["created_at", "score", "name", "findings", "total_requests"] = "created_at",
    order: Literal["asc", "desc"] = "desc",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    q = db.query(Assessment).options(selectinload(Assessment.findings))
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(Assessment.name.ilike(like), Assessment.profile_name.ilike(like)))
    if status:
        q = q.filter(Assessment.status == status)
    if profile_id:
        q = q.filter(Assessment.profile_id == profile_id)
    items = [assessment_summary(a) for a in q.all()]
    key = {
        "created_at": lambda x: x.created_at,
        "score": lambda x: (x.score is not None, x.score or 0),
        "name": lambda x: x.name.lower(),
        "findings": lambda x: sum(x.finding_counts.values()),
        "total_requests": lambda x: x.total_requests,
    }[sort]
    items.sort(key=key, reverse=order == "desc")
    return Paginated(total=len(items), items=items[offset: offset + limit])


@router.get("/assessments/{assessment_id}", response_model=AssessmentDetail)
def get_assessment(assessment_id: int, db: Session = Depends(get_db)):
    a = _get(db, assessment_id)
    out = AssessmentDetail.model_validate(a)
    out.finding_counts = assessment_summary(a).finding_counts
    out.findings.sort(key=lambda f: SEVERITY_ORDER.index(f.severity))
    return out


@router.delete("/assessments/{assessment_id}", status_code=204)
def delete_assessment(assessment_id: int, db: Session = Depends(get_db)):
    a = _get(db, assessment_id)
    if run_manager.is_running(assessment_id):
        raise HTTPException(409, "Stop the assessment before deleting it")
    db.delete(a)
    db.commit()


@router.delete("/assessments", status_code=200)
def delete_all(db: Session = Depends(get_db)):
    if run_manager.active_ids:
        raise HTTPException(409, "An assessment is running")
    n = db.query(Assessment).count()
    for a in db.query(Assessment).all():
        db.delete(a)
    db.commit()
    return {"deleted": n}


@router.post("/assessments/{assessment_id}/stop")
def stop_assessment(assessment_id: int, db: Session = Depends(get_db)):
    _get(db, assessment_id)
    if not run_manager.stop(assessment_id):
        raise HTTPException(409, "Assessment is not running")
    return {"stopping": True}


@router.get("/assessments/{assessment_id}/events", response_model=EventPage)
def get_events(assessment_id: int, after: int = Query(0, ge=0), limit: int = Query(500, ge=1, le=2000),
               db: Session = Depends(get_db)):
    a = db.get(Assessment, assessment_id)
    if a is None:
        raise HTTPException(404, "Assessment not found")
    evs = (db.query(TestEvent).filter(TestEvent.assessment_id == assessment_id, TestEvent.seq > after)
           .order_by(TestEvent.seq).limit(limit).all())
    done = len(a.check_results)
    progress = 1.0 if a.status in ("completed", "stopped", "failed") else done / max(len(a.checks), 1)
    return EventPage(status=a.status, events=[EventOut.model_validate(e) for e in evs],
                     total_requests=a.total_requests, progress=round(progress, 3))


@router.get("/assessments/{assessment_id}/report.json")
def report_json(assessment_id: int, db: Session = Depends(get_db)):
    a = _get(db, assessment_id)
    return JSONResponse(build_report(a), headers={
        "Content-Disposition": f'attachment; filename="cyberauth-report-{a.id}.json"'})


@router.get("/assessments/{assessment_id}/report.pdf")
def report_pdf(assessment_id: int, db: Session = Depends(get_db)):
    a = _get(db, assessment_id)
    pdf = render_pdf(build_report(a))
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="cyberauth-report-{a.id}.pdf"'})


@router.get("/findings", response_model=list[FindingWithAssessment])
def list_findings(
    db: Session = Depends(get_db),
    severity: Literal["critical", "high", "medium", "low", "info"] | None = None,
    check_id: str | None = Query(None, max_length=40),
    search: str | None = Query(None, max_length=100),
    assessment_id: int | None = Query(None, ge=1),
    latest_only: bool = False,
):
    q = db.query(Finding, Assessment).join(Assessment, Finding.assessment_id == Assessment.id)
    if severity:
        q = q.filter(Finding.severity == severity)
    if check_id:
        q = q.filter(Finding.check_id == check_id)
    if assessment_id:
        q = q.filter(Finding.assessment_id == assessment_id)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(Finding.name.ilike(like), Finding.cwe.ilike(like), Finding.owasp.ilike(like)))
    rows = q.order_by(Assessment.created_at.desc()).all()
    if latest_only:  # most recent completed assessment per profile
        latest: dict[str, int] = {}
        for a in db.query(Assessment).filter(Assessment.status == "completed").order_by(Assessment.created_at.desc()):
            latest.setdefault(a.profile_slug, a.id)
        rows = [r for r in rows if r[1].id in latest.values()]
    out = []
    for f, a in rows:
        item = FindingWithAssessment.model_validate(
            {**{c: getattr(f, c) for c in FindingWithAssessment.model_fields if hasattr(f, c)},
             "assessment_name": a.name, "profile_name": a.profile_name, "created_at": a.created_at})
        out.append(item)
    out.sort(key=lambda f: (SEVERITY_ORDER.index(f.severity), -f.created_at.timestamp()))
    return out
