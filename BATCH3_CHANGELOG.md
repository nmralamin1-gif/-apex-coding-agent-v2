# Apex Coding Agent V2 — Batch 3 Changelog

## Execution safety improvements

- Added POSIX process-session isolation for test subprocesses.
- On timeout, terminate the entire process group instead of only the immediate test-runner process.
- Added best-effort POSIX resource limits: CPU time, address space, process count, open file descriptors, core dumps, and per-output-file size.
- Replaced unbounded in-memory stdout/stderr pipes with file-backed temporary streams and bounded tail reads.
- Added regression tests for process-tree termination, bounded output, allowlisted targets, and normal test execution.

## Security limitation

These changes are defense-in-depth, not an OS sandbox. Test code still runs with the Apex process user's filesystem permissions. Do not run untrusted project tests until an OS-level sandbox/workspace isolation mechanism is designed and verified on the target OS.

## Validation

`python tools/validate.py`: ALL CHECKS PASSED.

- Unit: 194 passed
- Integration: 2 passed
- Security: 3 passed
- Benchmarks: 1 passed
- Compile and configured imports: passed

Total: 200 tests. Executed in Linux container; Termux/Android verification remains outstanding.
