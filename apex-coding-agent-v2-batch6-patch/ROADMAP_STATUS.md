# Roadmap Status — Apex Coding Agent V2

- Batch 2–3: user-reported Termux validation passed (194 unit tests, 2 integration, 3 security, 1 benchmark; combined validation stages all passed).
- Batch 4: user-reported Termux validation passed (202 unit tests, 2 integration, 3 security, 1 benchmark; combined validation stages all passed).
- Batch 5: durable workflow snapshots integrated with orchestrator session checkpoints; user-reported Termux validation passed (207 unit, 2 integration, 3 security, 1 benchmark).
- Batch 6: session persistence and workflow snapshot writes now share one SQLite transaction; injected-failure rollback tests pass in build container. Termux validation pending.

Known remaining work:
- Real provider smoke test with user-configured credentials (never included in test artifacts).
- Full process-death recovery test on Android.
- OS-level sandboxing for executing untrusted project code.
- Resolve Starlette/httpx deprecation warning after compatibility review.
