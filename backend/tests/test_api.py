"""REST API: validation, workflow, history, reports and settings."""
import json

from tests.conftest import wait_for


def start(client, profile_id, checks, name=None):
    body = {"profile_id": profile_id, "checks": checks}
    if name:
        body["name"] = name
    r = client.post("/api/assessments", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_health_and_security_headers(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"


def test_builtin_profiles_seeded(client, profile_ids):
    assert {"hardened", "vulnerable", "partial"} <= set(profile_ids)
    p = client.get(f"/api/lab/profiles/{profile_ids['hardened']}").json()
    assert all(p["mechanisms"].values())


def test_assessment_validation(client, profile_ids):
    pid = profile_ids["hardened"]
    assert client.post("/api/assessments", json={"profile_id": pid, "checks": ["port_scan"]}).status_code == 422
    assert client.post("/api/assessments", json={"profile_id": pid, "checks": []}).status_code == 422
    assert client.post("/api/assessments", json={"profile_id": pid, "checks": ["rate_limiting", "rate_limiting"]}).status_code == 422
    # No way to supply an external target (SSRF): unknown fields are rejected.
    r = client.post("/api/assessments", json={"profile_id": pid, "checks": ["rate_limiting"],
                                              "target_url": "http://169.254.169.254/"})
    assert r.status_code == 422
    assert client.post("/api/assessments", json={"profile_id": 9999, "checks": ["rate_limiting"]}).status_code == 404
    assert client.post("/api/assessments", json={"profile_id": pid, "checks": ["rate_limiting"],
                                                 "name": "<script>alert(1)</script>"}).status_code == 422


def test_full_assessment_workflow_and_reports(client, profile_ids):
    aid = start(client, profile_ids["vulnerable"], ["cookie_security", "security_headers", "mfa_enforcement"], "API run")
    a = wait_for(client, aid)
    assert a["status"] == "completed"
    assert a["score"] is not None and a["score"] < 50
    assert len(a["check_results"]) == 3
    assert any(f["key"] == "MFA_NOT_ENFORCED" for f in a["findings"])
    assert a["created_at"].endswith("Z")

    ev = client.get(f"/api/assessments/{aid}/events?after=0").json()
    assert ev["status"] == "completed" and ev["progress"] == 1.0
    assert any(e["kind"] == "request" and e["status_code"] for e in ev["events"])
    seqs = [e["seq"] for e in ev["events"]]
    assert seqs == sorted(seqs)
    later = client.get(f"/api/assessments/{aid}/events?after={seqs[-2]}").json()
    assert len(later["events"]) == 1

    rj = client.get(f"/api/assessments/{aid}/report.json")
    assert rj.status_code == 200 and "attachment" in rj.headers["content-disposition"]
    rep = rj.json()
    v = rep["vulnerabilities"][0]
    for field in ("name", "severity", "cwe", "owasp", "description", "evidence", "impact", "remediation"):
        assert v[field]
    assert "Lab-" not in json.dumps(rep)  # no synthetic passwords in reports

    pdf = client.get(f"/api/assessments/{aid}/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    findings = client.get("/api/findings", params={"severity": "high"}).json()
    assert findings and all(f["severity"] == "high" for f in findings)

    d = client.get("/api/dashboard").json()
    assert d["total_tests"] == 1 and d["vulnerabilities"] == len(a["findings"])
    assert d["response_times"]


def test_history_search_filter_sort_delete(client, profile_ids):
    a1 = start(client, profile_ids["hardened"], ["cookie_security"], "Alpha hardened")
    wait_for(client, a1)
    a2 = start(client, profile_ids["vulnerable"], ["cookie_security"], "Beta vulnerable")
    wait_for(client, a2)

    assert [i["id"] for i in client.get("/api/assessments", params={"search": "alpha"}).json()["items"]] == [a1]
    assert client.get("/api/assessments", params={"profile_id": profile_ids["vulnerable"]}).json()["total"] == 1
    by_score = client.get("/api/assessments", params={"sort": "score", "order": "asc"}).json()["items"]
    assert by_score[0]["id"] == a2
    assert client.get("/api/assessments", params={"sort": "bogus"}).status_code == 422

    assert client.delete(f"/api/assessments/{a1}").status_code == 204
    assert client.get(f"/api/assessments/{a1}").status_code == 404
    assert client.get("/api/findings", params={"assessment_id": a1}).json() == []


def test_concurrency_limit_and_stop(client, profile_ids):
    client.put("/api/settings", json={"failed_login_attempts": 6, "lockout_attempts": 8, "rate_limit_burst": 20,
                                      "timing_samples": 5, "request_interval_ms": 150, "max_requests_per_run": 200})
    aid = start(client, profile_ids["vulnerable"], ["failed_login", "account_lockout", "rate_limiting"])
    r = client.post("/api/assessments", json={"profile_id": profile_ids["hardened"], "checks": ["cookie_security"]})
    assert r.status_code == 409
    assert client.delete(f"/api/assessments/{aid}").status_code == 409
    assert client.post(f"/api/assessments/{aid}/stop").json() == {"stopping": True}
    a = wait_for(client, aid)
    assert a["status"] == "stopped" and a["score"] is None
    assert client.post(f"/api/assessments/{aid}/stop").status_code == 409


def test_settings_validation(client):
    s = client.get("/api/settings").json()
    assert s["max_requests_per_run"] == 200
    assert client.put("/api/settings", json={**s, "failed_login_attempts": 51}).status_code == 422
    assert client.put("/api/settings", json={**s, "max_requests_per_run": 100000}).status_code == 422
    assert client.put("/api/settings", json={**s, "rate_limit_burst": 30}).json()["rate_limit_burst"] == 30
    limits = client.get("/api/settings/limits").json()
    assert limits["max_requests_per_run"] == 500


def test_profile_crud(client, profile_ids):
    r = client.post("/api/lab/profiles", json={"name": "My Custom", "base_profile_id": profile_ids["vulnerable"]})
    assert r.status_code == 201
    p = r.json()
    assert p["slug"] == "my-custom" and not p["is_builtin"] and p["config"]["lockout_enabled"] is False
    cfg = {**p["config"], "lockout_enabled": True, "lockout_threshold": 3}
    u = client.put(f"/api/lab/profiles/{p['id']}", json={"config": cfg}).json()
    assert u["config"]["lockout_threshold"] == 3 and u["mechanisms"]["account_lockout"]
    bad = client.put(f"/api/lab/profiles/{p['id']}", json={"config": {**cfg, "lockout_threshold": 0}})
    assert bad.status_code == 422
    assert client.put(f"/api/lab/profiles/{p['id']}", json={"config": {**cfg, "evil": 1}}).status_code == 422
    assert client.delete(f"/api/lab/profiles/{profile_ids['hardened']}").status_code == 400
    assert client.delete(f"/api/lab/profiles/{p['id']}").status_code == 204


def test_restore_defaults(client, profile_ids):
    pid = profile_ids["hardened"]
    p = client.get(f"/api/lab/profiles/{pid}").json()
    client.put(f"/api/lab/profiles/{pid}", json={"config": {**p["config"], "rate_limit_enabled": False}})
    restored = client.post(f"/api/lab/profiles/{pid}/restore-defaults").json()
    assert restored["config"]["rate_limit_enabled"] is True


def test_playground(client, profile_ids):
    pid = profile_ids["hardened"]
    client.post("/api/lab/reset-state")
    r = client.post(f"/api/lab/profiles/{pid}/playground",
                    json={"action": "login", "username": "alice.test", "password": "Lab-Alice#2026"}).json()
    assert r["status_code"] == 200 and r["session_cookie"]
    assert client.post(f"/api/lab/profiles/{pid}/playground", json={"action": "me"}).json()["status_code"] == 200
    client.post(f"/api/lab/profiles/{pid}/playground", json={"action": "logout"})
    assert client.post(f"/api/lab/profiles/{pid}/playground", json={"action": "me"}).json()["status_code"] == 401
    # Fixed action set only — arbitrary paths/URLs are rejected.
    assert client.post(f"/api/lab/profiles/{pid}/playground", json={"action": "http://evil.com"}).status_code == 422
    assert client.post(f"/api/lab/profiles/{pid}/playground",
                       json={"action": "mfa_simulator", "challenge_id": "../../etc"}).status_code == 422


def test_validation_errors_do_not_echo_passwords(client, profile_ids):
    r = client.post(f"/api/lab/profiles/{profile_ids['hardened']}/playground",
                    json={"action": "login", "username": "alice.test", "password": "S3cr3t!" * 30})
    assert r.status_code == 422 and "S3cr3t" not in r.text


def test_accounts_endpoint(client):
    data = client.get("/api/lab/accounts").json()
    assert {a["username"] for a in data["accounts"]} == {"alice.test", "bob.test", "carol.admin"}
