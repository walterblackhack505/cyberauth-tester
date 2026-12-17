"""Background execution of assessments with persistence and stop control."""
from __future__ import annotations

import asyncio
import logging
import statistics
from typing import Any

from ..config import HARD_MAX_CONCURRENT_RUNS, HARD_MAX_RUN_SECONDS
from ..db import SessionLocal
from ..models import Assessment, CheckResult, Finding, TestEvent, utcnow
from ..security import redact_text
from .catalog import CHECKS, VULNS, compute_score
from .engine import CheckOutcome, RunCancelled, RunContext, RunLimits, run_checks

log = logging.getLogger("cyberauth.runner")


class ConcurrencyLimit(Exception):
    pass


class RunManager:
    def __init__(self) -> None:
        self._tasks: dict[int, asyncio.Task] = {}
        self._cancel: dict[int, asyncio.Event] = {}

    @property
    def active_ids(self) -> list[int]:
        return [k for k, t in self._tasks.items() if not t.done()]

    def ensure_capacity(self) -> None:
        if len(self.active_ids) >= HARD_MAX_CONCURRENT_RUNS:
            raise ConcurrencyLimit(f"Only {HARD_MAX_CONCURRENT_RUNS} assessment may run at a time.")

    def start(self, assessment_id: int) -> asyncio.Task:
        self.ensure_capacity()
        cancel = asyncio.Event()
        self._cancel[assessment_id] = cancel
        task = asyncio.create_task(self._run(assessment_id, cancel), name=f"assessment-{assessment_id}")
        self._tasks[assessment_id] = task
        task.add_done_callback(lambda _t: self._cancel.pop(assessment_id, None))
        return task

    def stop(self, assessment_id: int) -> bool:
        ev = self._cancel.get(assessment_id)
        if ev is None:
            return False
        ev.set()
        return True

    def is_running(self, assessment_id: int) -> bool:
        t = self._tasks.get(assessment_id)
        return bool(t and not t.done())

    async def wait(self, assessment_id: int) -> None:
        t = self._tasks.get(assessment_id)
        if t:
            await asyncio.shield(t)

    async def _run(self, assessment_id: int, cancel: asyncio.Event) -> None:
        with SessionLocal() as db:
            a = db.get(Assessment, assessment_id)
            if a is None:
                return
            a.status, a.started_at = "running", utcnow()
            db.commit()
            profile, checks, limits = a.profile_slug, list(a.checks), RunLimits(**a.limits)

        seq = 0

        def emit(ev: dict[str, Any]) -> None:
            nonlocal seq
            seq += 1
            with SessionLocal() as db:
                db.add(TestEvent(assessment_id=assessment_id, seq=seq, ts=utcnow(),
                                 check_id=ev.get("check_id"), kind=ev["kind"], level=ev.get("level", "info"),
                                 method=ev.get("method"), path=ev.get("path"), status_code=ev.get("status_code"),
                                 elapsed_ms=ev.get("elapsed_ms"), message=redact_text(ev.get("message", ""))))
                if ev["kind"] == "request":
                    a = db.get(Assessment, assessment_id)
                    if a:
                        a.total_requests = (a.total_requests or 0) + 1
                db.commit()

        async def on_result(cid: str, out: CheckOutcome) -> None:
            with SessionLocal() as db:
                db.add(CheckResult(assessment_id=assessment_id, check_id=cid, name=CHECKS[cid]["name"],
                                   status=out.status, summary=out.summary, requests=out.requests,
                                   duration_ms=round(out.duration_ms, 1)))
                for key, evidence in out.findings:
                    v = VULNS[key]
                    db.add(Finding(assessment_id=assessment_id, check_id=cid, key=v.key, name=v.name,
                                   severity=v.severity, cwe=v.cwe, owasp=v.owasp, description=v.description,
                                   impact=v.impact, remediation=v.remediation,
                                   evidence=[redact_text(e) for e in evidence]))
                    emit({"kind": "result", "level": "critical" if v.severity in ("critical", "high") else "warning",
                          "check_id": cid, "message": f"Vulnerability: {v.name} [{v.severity.upper()} · {v.cwe}]"})
                db.commit()

        ctx = RunContext(profile, f"run-{assessment_id}", limits, emit=emit, cancel=cancel)
        status, error = "completed", None
        emit({"kind": "info", "level": "info",
              "message": f"Assessment started against lab profile '{profile}' — {len(checks)} check(s), "
                         f"budget {ctx.limits.max_requests_per_run} requests"})
        try:
            await asyncio.wait_for(run_checks(ctx, checks, on_result), timeout=HARD_MAX_RUN_SECONDS)
        except RunCancelled:
            status = "stopped"
            emit({"kind": "info", "level": "warning", "message": "Assessment stopped by user."})
        except asyncio.TimeoutError:
            status, error = "failed", f"Run exceeded the {HARD_MAX_RUN_SECONDS}s time limit."
            emit({"kind": "error", "level": "critical", "message": error})
        except Exception as e:  # pragma: no cover - unexpected failure path
            log.exception("assessment %s failed", assessment_id)
            status, error = "failed", f"{type(e).__name__}: {redact_text(str(e))}"
            emit({"kind": "error", "level": "critical", "message": error})
        finally:
            await ctx.close()

        with SessionLocal() as db:
            a = db.get(Assessment, assessment_id)
            if a is None:  # deleted while running
                return
            done_ids = {c.check_id for c in a.check_results}
            for cid in checks:
                if cid not in done_ids:
                    db.add(CheckResult(assessment_id=assessment_id, check_id=cid, name=CHECKS[cid]["name"],
                                       status="skipped", summary="Not executed (run stopped)."))
            a.status, a.error, a.finished_at = status, error, utcnow()
            a.score = compute_score([f.severity for f in a.findings]) if status == "completed" else None
            a.avg_response_ms = round(statistics.mean(ctx.response_times), 2) if ctx.response_times else None
            db.commit()
            summary = f"Finished: {status}. {len(a.findings)} finding(s)" + (f", score {a.score}/100" if a.score is not None else "")
        emit({"kind": "info", "level": "success" if status == "completed" else "warning", "message": summary})


run_manager = RunManager()


def mark_interrupted_runs() -> None:
    with SessionLocal() as db:
        for a in db.query(Assessment).filter(Assessment.status.in_(["queued", "running"])).all():
            a.status, a.error, a.finished_at = "failed", "Interrupted by server restart.", utcnow()
        db.commit()
