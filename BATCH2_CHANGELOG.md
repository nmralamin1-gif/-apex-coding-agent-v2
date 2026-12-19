# Apex Coding Agent V2 — Batch 2 Changelog

Date: 2026-12-19

## Scope

- M1: recover from malformed tool argument JSON without failing the task immediately.
- M2: prevent synchronous analysis/tool handlers from blocking the API event loop.
- M5: keep backup artifacts out of source indexing and bound backup retention.

## Implementation

1. `ToolCall` carries an optional `parse_error`. The provider parser converts malformed/non-object arguments into an empty argument object plus a parse error.
2. The orchestrator turns that parse error into a tool-result message and skips execution, allowing the model to retry with corrected arguments.
3. Project analysis uses `asyncio.to_thread`. Synchronous registry handlers use `asyncio.to_thread`; coroutine handlers remain async.
4. `.apex_backups` is excluded from filesystem search, source scanning, import mapping, project signatures, and code-quality traversal.
5. Backup pruning retains at most 20 newest `.bak` files and removes files older than 30 days.

## Verification

`python -m compileall -q apex tests`: PASS

`python tools/validate.py`: PASS
- Unit: 191 passed
- Integration: 2 passed
- Security: 3 passed
- Benchmarks: 1 passed
- Module imports: all configured imports passed
- Overall: ALL CHECKS PASSED

Total tests: 197. Validation ran in the provided Linux container, not on the target Android/Termux device. Termux verification remains required.
