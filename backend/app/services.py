"""Shared data-access helpers."""
from __future__ import annotations

from collections import Counter

from sqlalchemy.orm import Session

from .lab.profiles import BUILTIN_PROFILES, LabConfig, mechanism_summary
from .models import AppSetting, Assessment, LabProfile
from .schemas import AssessmentSummary, ProfileOut, RunSettings
from .tester.engine import RunLimits

RUN_SETTINGS_KEY = "run_settings"


def seed_builtin_profiles(db: Session) -> None:
    existing = {p.slug for p in db.query(LabProfile.slug).all()}
    for p in BUILTIN_PROFILES:
        if p["slug"] not in existing:
            db.add(LabProfile(slug=p["slug"], name=p["name"], description=p["description"],
                              config=p["config"].model_dump(), is_builtin=True))
    db.commit()


def profile_out(p: LabProfile) -> ProfileOut:
    cfg = LabConfig.model_validate(p.config)
    out = ProfileOut.model_validate(p)
    out.config = cfg
    out.mechanisms = mechanism_summary(cfg)
    return out


def get_run_settings(db: Session) -> RunSettings:
    row = db.get(AppSetting, RUN_SETTINGS_KEY)
    if row is None:
        return RunSettings()
    try:
        return RunSettings.model_validate(row.value)
    except Exception:
        return RunSettings()


def save_run_settings(db: Session, s: RunSettings) -> RunSettings:
    row = db.get(AppSetting, RUN_SETTINGS_KEY)
    if row is None:
        db.add(AppSetting(key=RUN_SETTINGS_KEY, value=s.model_dump()))
    else:
        row.value = s.model_dump()
    db.commit()
    return s


def run_limits_from_settings(s: RunSettings) -> RunLimits:
    return RunLimits(**s.model_dump()).clamp()


def assessment_summary(a: Assessment) -> AssessmentSummary:
    out = AssessmentSummary.model_validate(a)
    out.finding_counts = dict(Counter(f.severity for f in a.findings))
    return out
