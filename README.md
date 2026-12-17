# CyberAuth Tester

A web-based **authentication security testing platform** with a built-in, isolated authentication laboratory.
Switch protections on and off (rate limiting, lockout, CAPTCHA, MFA, throttling, error handling, session
hardening), run bounded security checks against them, watch every request in a live console, and export
professional vulnerability reports mapped to **CWE** and **OWASP**.

> **Scope:** CyberAuth Tester tests only its own built-in lab. It has no target-URL input, no wordlists and
> no password discovery. It is a training and demonstration tool for authentication defences, not a scanner
> for third-party systems.

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Tailwind CSS 4, Recharts, Lucide, Vite |
| Backend | Python 3.10+, FastAPI, SQLAlchemy 2, Pydantic 2, httpx |
| Database | SQLite |
| Reports | ReportLab (PDF), JSON |
| Tests | Pytest (backend), Vitest (frontend) |
| Deployment | Docker / docker-compose, Windows script, GitHub Codespaces devcontainer |

---

## Features

**Dashboard.** Total tests, detected vulnerabilities, security score, authentication protection status,
a response-time chart, a severity breakdown, a protection matrix for every lab profile, the score trend and
recent history.

**Security Lab.** An in-process authentication server with three synthetic accounts and three built-in
profiles: *Hardened*, *Intentionally Vulnerable* and *Partially Protected*. You can also create your own.
Every mechanism is configurable:

- Rate limiting (requests / window → HTTP 429 + `Retry-After`)
- Account lockout (threshold / duration → HTTP 423)
- CAPTCHA simulation (arithmetic challenge after N failures)
- MFA simulation (one-time code from a simulated authenticator, for `carol.admin`)
- Progressive login throttling (exponential back-off)
- Error handling (generic messages, suppressed debug output, constant-time user lookup)
- Session management (cookie flags, ID randomness and rotation, server-side logout, TTL, security headers)

The lab also has a side-by-side **profile comparison** and a **manual login playground** that shows raw
status codes, timings, headers and cookies.

**Authentication Tester.** Nine bounded checks:

| Check | What it verifies | Possible findings |
|---|---|---|
| Failed Login Handling | Fixed wrong passwords; throttling and CAPTCHA behaviour | CWE-799 |
| Account Lockout Verification | Correct password refused after N failures | CWE-307 |
| Rate Limiting Verification | HTTP 429 within a bounded burst | CWE-770 |
| Response Time Analysis | Timing difference between existing and unknown users | CWE-208 |
| Authentication Error Analysis | Message/status differences, stack traces | CWE-204, CWE-209 |
| Session Security Analysis | Fixation, ID entropy, logout invalidation, lifetime | CWE-384, CWE-330, CWE-613 |
| Cookie Security Checks | HttpOnly, Secure, SameSite | CWE-1004, CWE-614, CWE-1275 |
| Security Header Analysis | CSP, XFO, nosniff, HSTS, Referrer-Policy, no-store, disclosure | CWE-693, CWE-1021, CWE-319, CWE-525, CWE-200 |
| MFA Enforcement | Privileged account cannot log in with a password alone | CWE-308 |

**Live Test Console.** A terminal-style stream with request timestamps, HTTP status codes, response times,
protection events (rate limit, lockout, CAPTCHA, MFA), colour-coded results, filters, and start/stop
controls.

**Vulnerability Reports.** Each finding includes its name, severity, CWE, OWASP Top 10 2021 category plus
WSTG/ASVS reference, technical description, test evidence, impact and remediation. Reports export to **PDF**
and **JSON**.

**Test History.** Every assessment is stored in SQLite, with search, status and profile filters, sortable
columns, deletion, and PDF/JSON export.

**Security score.** 100 minus weighted findings (critical 25, high 15, medium 8, low 3, info 0), floored at 0.

---

## Safety model

| Requirement | How it is enforced |
|---|---|
| Testing restricted to the built-in lab | The lab is a separate ASGI app with **no network listener**. The tester and playground reach it only through an in-process `httpx.ASGITransport` at the fixed address `http://lab.internal`. |
| No SSRF | No API accepts a URL, host or path. `ensure_internal_target()` rejects every target except the internal lab address. Unknown request fields (e.g. `target_url`) are rejected with 422. The playground offers a fixed set of actions only. |
| Vulnerable services never exposed | Vulnerable profiles exist only inside the process. The UI binds to `127.0.0.1` by default, and docker-compose publishes the port on `127.0.0.1` only. |
| Backend-enforced test limits | Hard caps in `backend/app/config.py`: 50 attempts per check, 20 timing samples, 500 requests per run, 300 s per run, one concurrent run. Settings are validated, then clamped again in the engine. |
| No plaintext passwords in logs | Request labels never contain passwords. A logging filter, event persistence and report evidence all pass through `redact_text()`. Validation errors never echo submitted values. |
| Fixed synthetic credentials only | Three published lab accounts plus fixed `wrong-password-01…50`. No wordlists, no guessing. |
| Input validation | Pydantic models with `extra="forbid"`, length and pattern limits, enum-checked check IDs, a 64 KB body limit. |
| Hardened control plane | The CyberAuth API sends CSP, `X-Frame-Options: DENY`, nosniff, `Referrer-Policy` and `Cache-Control: no-store`. CORS is limited to the dev origin. |

Synthetic accounts (lab only):

| Username | Password | Notes |
|---|---|---|
| `alice.test` | `Lab-Alice#2026` | standard user |
| `bob.test` | `Lab-Bob#2026` | standard user (used for lockout checks) |
| `carol.admin` | `Lab-Carol#2026` | admin, MFA enrolled |

---

## Quick start

Requirements: **Python 3.10+** and **Node.js 20+** (Node 22 recommended). Docker is optional.

### Windows

```bat
git clone https://github.com/walterblackhack505/cyberauth-tester.git
cd cyberauth-tester
start.bat
```

The script creates `backend\.venv`, installs Python and npm dependencies, opens two console windows
(API on http://127.0.0.1:8000, UI on http://127.0.0.1:5173) and launches your browser.
Run `start.bat prod` to build the frontend and serve everything from http://127.0.0.1:8000.

<details>
<summary>Manual steps (PowerShell)</summary>

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.main            # API on http://127.0.0.1:8000

# second terminal
cd frontend
npm install
npm run dev                   # UI on http://127.0.0.1:5173
```
</details>

### Linux / macOS

```bash
./start.sh          # dev: API :8000 + Vite :5173
./start.sh prod     # build frontend, serve everything on :8000
```

### GitHub Codespaces

1. Open the repo on GitHub → **Code → Codespaces → Create codespace on main**.
2. The devcontainer installs Python and Node dependencies automatically.
3. Run `./start.sh`. Port **5173** opens in the browser (forwarded ports are private by default; keep them private).

### Docker

```bash
docker compose up --build -d
# open http://127.0.0.1:8000
docker compose down          # stop (data persists in the cyberauth-data volume)
```

The container runs as a non-root user with a read-only filesystem, `no-new-privileges`, all capabilities
dropped, and the port published on `127.0.0.1` only.

---

## Using the platform

1. **Security Lab → Protection profiles.** Review or edit a profile, or create a custom one. Saving resets
   that profile's lab state.
2. **Authentication Tester.** Pick a profile and the checks to run, then press **Start test**. Watch the live
   console; press **Stop** at any time.
3. **Vulnerabilities.** Browse findings across runs, filter by severity, search by name/CWE/OWASP, and group
   duplicates.
4. **Reports.** Open the full report for any finished assessment and export it as **PDF** or **JSON**.
5. **Test History.** Search, filter, sort, export or delete stored assessments.
6. **Settings.** Tune attempts per check, timing samples, request interval and request budget (within the
   hard caps). Reset lab state or clear all history.

Tip: compare *Hardened* (score 100) with *Intentionally Vulnerable* (22 findings, score 0). Then turn on one
protection at a time and re-test to see which findings disappear.

---

## Running tests

```bash
cd backend
python -m pytest            # 43 tests: lab behaviour, detection accuracy, limits, SSRF guard, API, reports, redaction

cd ../frontend
npm test                    # Vitest unit tests
npm run typecheck           # TypeScript
npm run build               # production build
```

CI (`.github/workflows/ci.yml`) runs all of the above on every push and pull request.

---

## Configuration

Copy `.env.example` to `.env` (the start scripts do this for you). All variables use the `CYBERAUTH_` prefix:

| Variable | Default | Purpose |
|---|---|---|
| `CYBERAUTH_HOST` | `127.0.0.1` | Bind address for `python -m app.main` |
| `CYBERAUTH_PORT` | `8000` | API/UI port |
| `CYBERAUTH_DATABASE_URL` | `sqlite:///backend/data/cyberauth.db` | SQLite location |
| `CYBERAUTH_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Dev-server origins |
| `CYBERAUTH_LAB_HASH_ITERATIONS` | `250000` | PBKDF2 work factor for lab accounts (drives the timing signal) |
| `CYBERAUTH_LOG_LEVEL` | `INFO` | Log level |
| `VITE_BACKEND_URL` | `http://127.0.0.1:8000` | Vite proxy target |

---

## API overview

Interactive docs are at http://127.0.0.1:8000/docs while the backend is running.

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | Health and version |
| GET | `/api/dashboard` | Dashboard aggregates |
| GET | `/api/checks` | Available checks |
| GET/POST | `/api/lab/profiles` | List / create profiles |
| GET/PUT/DELETE | `/api/lab/profiles/{id}` | Read / update / delete a profile |
| POST | `/api/lab/profiles/{id}/restore-defaults` | Reset a built-in profile |
| POST | `/api/lab/profiles/{id}/playground` | Send one fixed-action request to the lab |
| GET | `/api/lab/accounts` | Synthetic accounts |
| POST | `/api/lab/reset-state` | Clear counters, lockouts and sessions |
| POST/GET | `/api/assessments` | Start / list (search, status, profile_id, sort, order) |
| GET/DELETE | `/api/assessments/{id}` | Detail / delete |
| POST | `/api/assessments/{id}/stop` | Stop a running assessment |
| GET | `/api/assessments/{id}/events?after=N` | Live console events |
| GET | `/api/assessments/{id}/report.json` / `report.pdf` | Report export |
| GET | `/api/findings` | Findings across assessments |
| GET/PUT | `/api/settings` | Run limits (validated against `/api/settings/limits`) |

---

## Project structure

```
cyberauth-tester/
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI app, security headers, SPA serving
│   │   ├── config.py          # settings + hard safety limits
│   │   ├── models.py          # SQLAlchemy models (profiles, assessments, findings, events)
│   │   ├── schemas.py         # Pydantic request/response validation
│   │   ├── security.py        # PBKDF2 hashing, log/event redaction
│   │   ├── lab/               # in-process authentication lab (profiles, accounts, state, app)
│   │   ├── tester/            # catalog (CWE/OWASP), engine (checks), runner (background jobs)
│   │   ├── reports/           # report builder + PDF renderer
│   │   └── api/               # REST routers
│   ├── tests/                 # pytest suite
│   └── requirements.txt
├── frontend/
│   ├── src/{pages,components,lib}
│   └── package.json
├── .devcontainer/             # GitHub Codespaces
├── .github/workflows/ci.yml
├── Dockerfile, docker-compose.yml
├── start.bat, start.sh
└── .env.example
```

---

## Troubleshooting

- **"Backend offline" in the sidebar.** Make sure the API is running on port 8000 (`python -m app.main` in `backend`).
- **`npm run dev` shows "Blocked request. This host is not allowed".** Add the host to `server.allowedHosts` in `frontend/vite.config.ts`.
- **PowerShell refuses to run `Activate.ps1`.** Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or use `start.bat`.
- **The timing check doesn't flag the vulnerable profile on a very fast machine.** Raise `CYBERAUTH_LAB_HASH_ITERATIONS`.
- **409 when starting a test.** Only one assessment runs at a time. Stop the running one first.

## License

MIT. For education and defensive testing of the built-in lab only.
