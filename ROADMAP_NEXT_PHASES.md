# Next Phases — Apex Coding Agent V2

## Batch 6 — Atomic persistence and crash consistency
- Persist session and workflow snapshot in one transaction.
- Add fault-injection tests for crashes between checkpoints.
- Verify recovery consistency across tasks, sessions, approvals, and tool execution journal.

## Batch 7 — End-to-end coding workflow
- Exercise inspect → plan → approval → edit → review → verify using fake provider and isolated temporary workspace.
- Assert actual file hashes and tool journal state, not only task status.
- Test denial, timeout, malformed tool call, and interrupted execution paths.

## Batch 8 — Android operational hardening
- Termux process lifecycle and restart tests.
- Resource limits that are actually supported by Android.
- Clear warning that subprocess resource limits are not a full sandbox.
- Local API authentication and loopback-only deployment checks.

## Batch 9 — Provider compatibility
- Optional live smoke test with explicit user initiation and configured provider.
- Verify tool-call schema, usage reporting, retry behavior, and streaming behavior against the chosen provider.
- No credentials or paid network calls in automated CI tests.
