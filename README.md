# Apex Coding Agent 2.0

A local-first software engineering agent intended for Android Termux. Model inference is provided by a configurable OpenAI-compatible API; project files, task state, approvals, and knowledge remain in the local workspace/database.

## Requirements
- Python 3.11+ (tested in this workspace on Python 3.13; the target Termux installation may use a different version).
- Termux packages: `python`, `git`, and optionally `clang` for packages that need compilation.
- Dependencies: FastAPI, Uvicorn, HTTPX.

## Install
```bash
pkg update && pkg upgrade
pkg install python git -y
cd ~/apex-coding-agent
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configuration
Set environment variables in a private `.env.local` or export them in the shell. Do not commit secrets.

| Variable | Purpose |
|---|---|
| `APEX_API_BASE_URL` | OpenAI-compatible provider base URL, e.g. provider `/v1` endpoint |
| `APEX_API_KEY` | Provider API key |
| `APEX_MODEL` | Model identifier |
| `APEX_API_TOKEN` | Local API bearer token; use a random value with at least 32 characters |
| `APEX_HOST` | Defaults to `127.0.0.1`; keep loopback unless you have separately secured network access |
| `APEX_PORT` | Defaults to `8765` |
| `APEX_DATABASE` | Defaults to `data/apex.db` |
| `APEX_WORKSPACE` | Defaults to `workspace` |

The application does not automatically load `.env.local`; export variables before launch or use a shell script that reads it securely. Never paste keys into source files or issue trackers.

## Run
```bash
source .venv/bin/activate
export APEX_API_BASE_URL='https://provider.example/v1'
export APEX_API_KEY='...'
export APEX_MODEL='...'
export APEX_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python run.py
```
Open `http://127.0.0.1:8765/ui` in the phone browser. Health is at `/health`.

## Main API
- `GET /health` — health and database status.
- `GET /api/provider/status` — provider configuration metadata (never returns the API key).
- `POST /api/tasks` — create and execute a task; Bearer token required.
- `GET /api/tasks/{task_id}` and `/events` — task state/events; Bearer token required.
- `GET /api/tasks/{task_id}/approvals` — safe approval metadata only; Bearer token required.
- `POST /api/tasks/{task_id}/approvals/{approval_id}/approve|reject` — resolve an approval; Bearer token required.
- `POST /api/projects/analyze` — project code-intelligence report; Bearer token required.
- `POST /api/plans` and `GET /api/plans/{plan_id}` — persist/retrieve a structured plan; Bearer token required.

All project paths are relative to the configured workspace. The agent must not operate outside it.

## Permissions and safety
- Read-only tools can run without approval.
- Write and execute permission classes require persistent, task-bound, one-time approval.
- File writes use backups and hash checks; filesystem race-hardening is not yet formally proven against hostile concurrent local processes.
- The test runner supports only predefined `unittest` targets (`unit`, `integration`, `security`); it does not accept arbitrary shell commands.
- Keep the API on loopback. No CORS wildcard is enabled. Do not expose the port to public networks.
- Provider URL checks are preliminary. DNS rebinding/private-address resolution and connection pinning are not fully implemented; do not treat the current URL validator as a complete SSRF defense.
- Test code is executable code. Run tests only for projects you trust.

## Tests
Initialize the local database and run all suites:
```bash
python tools/validate.py
```
Individual suites:
```bash
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/integration -v
python -m unittest discover -s tests/security -v
python -m unittest discover -s tests/benchmarks -v
```

## Implemented capability map
- Phases 1–3: core, provider engine, structured tool calls, permission/approval system, task/session persistence, recovery, and API.
- Phase 4: Python-oriented project scanning, semantic indexing/search, relationships, dependency/impact analysis, context packing, quality diagnostics, and unified analysis.
- Phase 5: structured task plans, acceptance criteria, dependency ordering, plan persistence/revisions.
- Phase 6: guarded workflow state coordinator. Full autonomous multi-step edit/review loop still requires further orchestration integration.
- Phase 7: bounded predefined test runner and verification utilities. OS-level sandboxing/resource isolation is not provided.
- Phase 8: project knowledge with source provenance, stale marking, and explicit deletion.
- Phase 9: mobile-first local web interface and authenticated API endpoints.
- Phase 10: baseline security checks, regression suites, and benchmark primitives. Target-device battery/performance benchmarking and release packaging remain deployment tasks.

## Known limitations
- Code intelligence is currently Python-centric and import resolution is heuristic.
- Framework detection may have false positives.
- Relationship analysis resolves unique symbol names; ambiguous matches are intentionally left unresolved.
- Quality checks are lightweight diagnostics, not a replacement for Ruff, mypy, Pyright, or a full SAST engine.
- Planning and workflow coordinator are foundations; they do not yet autonomously execute every plan step end-to-end.
- Benchmark helper reports local callable timing only; it does not claim Android hardware performance results.
