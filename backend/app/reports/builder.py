from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from ..lab.profiles import LabConfig, mechanism_summary
from ..models import Assessment
from ..tester.catalog import CHECKS, SEVERITY_ORDER

REPORT_VERSION = "1.0"


def _iso(d: datetime | None) -> str | None:
    if d is None:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.isoformat()


def build_report(a: Assessment) -> dict:
    findings = sorted(a.findings, key=lambda f: SEVERITY_ORDER.index(f.severity))
    counts = Counter(f.severity for f in findings)
    cfg = LabConfig.model_validate(a.profile_snapshot)
    duration = None
    if a.started_at and a.finished_at:
        duration = round((a.finished_at - a.started_at).total_seconds(), 2)
    if a.score is None:
        rating = "Incomplete"
    elif a.score >= 90:
        rating = "Strong"
    elif a.score >= 70:
        rating = "Moderate"
    elif a.score >= 40:
        rating = "Weak"
    else:
        rating = "Critical"
    return {
        "report_version": REPORT_VERSION,
        "tool": "CyberAuth Tester",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": {
            "target": f"Built-in local authentication lab — profile '{a.profile_slug}'",
            "note": "In-process laboratory with synthetic accounts only. No external systems were contacted.",
        },
        "assessment": {
            "id": a.id, "name": a.name, "status": a.status,
            "profile": {"slug": a.profile_slug, "name": a.profile_name,
                        "mechanisms": mechanism_summary(cfg), "configuration": cfg.model_dump()},
            "started_at": _iso(a.started_at), "finished_at": _iso(a.finished_at), "duration_seconds": duration,
            "total_requests": a.total_requests, "avg_response_ms": a.avg_response_ms, "limits": a.limits,
        },
        "summary": {
            "security_score": a.score, "rating": rating, "total_findings": len(findings),
            "by_severity": {s: counts.get(s, 0) for s in SEVERITY_ORDER},
        },
        "checks": [
            {"id": c.check_id, "name": c.name, "status": c.status, "summary": c.summary,
             "requests": c.requests, "duration_ms": c.duration_ms,
             "description": CHECKS.get(c.check_id, {}).get("description", "")}
            for c in a.check_results
        ],
        "vulnerabilities": [
            {"id": f"CAT-{a.id}-{i + 1:02d}", "key": f.key, "name": f.name, "severity": f.severity,
             "cwe": f.cwe, "cwe_url": f"https://cwe.mitre.org/data/definitions/{f.cwe.split('-')[-1]}.html",
             "owasp": f.owasp, "check": f.check_id, "description": f.description, "evidence": f.evidence,
             "impact": f.impact, "remediation": f.remediation}
            for i, f in enumerate(findings)
        ],
    }
