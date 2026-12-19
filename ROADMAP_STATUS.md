# Roadmap Status — Apex Coding Agent V2

- Batch 2–3: user-reported Termux validation passed (194 unit tests, 2 integration, 3 security, 1 benchmark; combined validation stages all passed).
- Batch 4: user-reported Termux validation passed (202 unit tests, 2 integration, 3 security, 1 benchmark; combined validation stages all passed).
- Batch 5: durable workflow snapshots integrated with orchestrator session checkpoints; build-container validation passed. Termux validation pending.

Known remaining work:
- Atomic transaction spanning session and workflow snapshot writes.
- Real provider smoke test with user-configured credentials (never included in test artifacts).
- Full process-death recovery test on Android.
- OS-level sandboxing for executing untrusted project code.
- Resolve Starlette/httpx deprecation warning after compatibility review.
