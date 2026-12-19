# Apex Coding Agent V2 — Batch 5

## Scope
Durable workflow snapshots connected to the orchestrator's existing session lifecycle.

## Changes
- Added `workflow_snapshots` SQLite table, created idempotently through the existing schema initializer.
- Added `WorkflowRepository` with validated status/counters, JSON snapshot decoding, monotonic version increments, and task foreign-key checks.
- Connected `AgentOrchestrator._save_session()` to persist a workflow snapshot after each session checkpoint.
- Synchronized workflow snapshot status to `failed` when startup recovery marks an interrupted task failed.
- Added authenticated `GET /api/tasks/{task_id}/workflow` endpoint.
- Added repository tests and an orchestrator integration assertion for completed workflow persistence.

## Safety / semantics
- Workflow snapshots are observability and recovery metadata; they do not authorize tools or bypass approval checks.
- Recovery does not automatically replay interrupted tool calls. Existing fail-closed recovery semantics remain unchanged.
- Snapshot writes occur after session writes, not in the same database transaction. A process crash between the two can leave a stale snapshot; the session and tool-execution journal remain authoritative.

## Validation
Validated in the build container with Python 3.13:
- Compile: PASS
- Unit: 207 tests (including new repository tests and orchestrator persistence assertion)
- Integration: 2 PASS
- Security: 3 PASS
- Benchmarks: 1 PASS
- Module imports: PASS

Termux / Android validation is pending user execution.
