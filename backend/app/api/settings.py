from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import LimitsOut, RunSettings
from ..services import get_run_settings, save_run_settings

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=RunSettings)
def read_settings(db: Session = Depends(get_db)):
    return get_run_settings(db)


@router.put("", response_model=RunSettings)
def update_settings(body: RunSettings, db: Session = Depends(get_db)):
    return save_run_settings(db, body)


@router.post("/reset", response_model=RunSettings)
def reset_settings(db: Session = Depends(get_db)):
    return save_run_settings(db, RunSettings())


@router.get("/limits", response_model=LimitsOut)
def limits():
    return LimitsOut()
