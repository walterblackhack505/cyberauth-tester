import os
import tempfile
import time
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="cyberauth-test-"))
os.environ["CYBERAUTH_DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["CYBERAUTH_FRONTEND_DIST"] = str(_TMP / "no-dist")

from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal, init_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import AppSetting, Assessment  # noqa: E402
from app.services import seed_builtin_profiles  # noqa: E402

init_engine()
with SessionLocal() as _db:
    seed_builtin_profiles(_db)


@pytest.fixture(scope="session")
def client():
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture(autouse=True)
def clean_db():
    yield
    with SessionLocal() as db:
        for a in db.query(Assessment).all():
            db.delete(a)
        db.query(AppSetting).delete()
        db.commit()


@pytest.fixture
def profile_ids(client):
    return {p["slug"]: p["id"] for p in client.get("/api/lab/profiles").json()}


def wait_for(client, assessment_id: int, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        a = client.get(f"/api/assessments/{assessment_id}").json()
        if a["status"] in ("completed", "stopped", "failed"):
            return a
        time.sleep(0.2)
    raise AssertionError(f"assessment {assessment_id} did not finish in {timeout}s")
