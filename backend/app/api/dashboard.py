from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..lab.profiles import LabConfig, mechanism_summary
from ..models import Assessment, Finding, LabProfile, TestEvent
from ..services import assessment_summary
from ..tester.catalog import SEVERITY_ORDER

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    assessments = (db.query(Assessment).options(selectinload(Assessment.findings))
                   .order_by(Assessment.created_at.desc()).all())
    completed = [a for a in assessments if a.status == "completed"]
    findings = db.query(Finding).all()
    sev = Counter(f.severity for f in findings)

    latest_per_profile: dict[str, Assessment] = {}
    for a in completed:
        latest_per_profile.setdefault(a.profile_slug, a)

    profiles = []
    for p in db.query(LabProfile).order_by(LabProfile.id).all():
        mech = mechanism_summary(LabConfig.model_validate(p.config))
        latest = latest_per_profile.get(p.slug)
        profiles.append({
            "id": p.id, "slug": p.slug, "name": p.name, "mechanisms": mech,
            "enabled": sum(mech.values()), "total": len(mech),
            "latest_score": latest.score if latest else None,
            "latest_assessment_id": latest.id if latest else None,
        })

    # Response-time series: requests of the most recent assessment that has events.
    series = []
    source = None
    for a in assessments[:10]:
        evs = (db.query(TestEvent).filter(TestEvent.assessment_id == a.id, TestEvent.kind == "request")
               .order_by(TestEvent.seq).limit(300).all())
        if evs:
            source = {"id": a.id, "name": a.name, "profile_name": a.profile_name}
            series = [{"n": i + 1, "ms": e.elapsed_ms, "status": e.status_code, "check": e.check_id}
                      for i, e in enumerate(evs)]
            break

    # Score trend over the last completed assessments (oldest first)
    trend = [{"id": a.id, "label": f"#{a.id}", "score": a.score, "profile": a.profile_name,
              "findings": len(a.findings)} for a in reversed(completed[:12])]

    latest_score = completed[0].score if completed else None
    avg_score = round(sum(a.score or 0 for a in completed) / len(completed)) if completed else None
    return {
        "total_tests": len(assessments),
        "completed_tests": len(completed),
        "total_requests": sum(a.total_requests for a in assessments),
        "vulnerabilities": len(findings),
        "open_high_critical": sev.get("critical", 0) + sev.get("high", 0),
        "security_score": latest_score,
        "average_score": avg_score,
        "severity": [{"severity": s, "count": sev.get(s, 0)} for s in SEVERITY_ORDER],
        "profiles": profiles,
        "recent": [assessment_summary(a).model_dump(mode="json") for a in assessments[:6]],
        "response_times": series,
        "response_source": source,
        "score_trend": trend,
    }
