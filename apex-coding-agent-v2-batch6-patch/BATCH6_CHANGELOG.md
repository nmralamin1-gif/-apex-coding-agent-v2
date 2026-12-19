# Batch 6 — Atomic persistence and crash consistency

## Changes
- `AgentOrchestrator._save_session()` now writes the agent session and workflow snapshot inside one shared SQLite transaction.
- `SessionRepository.save()` accepts an optional existing SQLite connection. When supplied, it participates in the caller's transaction and does not commit or close that connection.
- `WorkflowRepository.save()` accepts the same optional connection behavior.
- Existing repository calls remain backward-compatible: calls without a connection continue to own and commit their transactions.
- Added `tests/unit/test_batch6_atomicity.py` with success-consistency and injected-failure rollback tests.

## Why
Previously, the session was committed first and the workflow snapshot committed separately. A failure between those writes could leave two durable records describing different workflow states. The shared transaction makes both writes commit or roll back together.

## Validation in build container
- `python -m compileall -q apex tests`: PASS
- `python tools/validate.py`: PASS
- Unit: 209 passed
- Integration: 2 passed
- Security: 3 passed
- Benchmark: 1 passed
- Module imports: 23 passed
- Total test cases across suites: 215 passed

This is build-container validation, not Termux validation. Run the install and validation steps on the Android device before treating Batch 6 as complete.

## Scope limits
- This batch does not claim full power-loss durability beyond SQLite's configured behavior, multi-process orchestration safety, or OS-level sandboxing.
- No live provider calls or credentials are required.
