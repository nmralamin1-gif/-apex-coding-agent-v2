# Changelog — Autonomous Workflow / E2E integration

- Added durable autonomous workflow records tied to the parent task and saved plan.
- Runs each plan step as a unique child task to respect the one-start-per-task orchestrator contract.
- Persists child task and approval identifiers; resolves approval through the existing orchestrator resume path.
- Added authenticated workflow create, status, and approval-resolution API routes.
- Added E2E wrapper using the existing SafeTestRunner contract; existing runner was not replaced.
- Added conservative recovery behavior to avoid replaying uncertain tool executions after restart.
- Added regression tests for step sequencing, no replay after completion, and approval pause/resume.

Validation in build environment: 212 unit + 2 integration + 3 security + 1 benchmark tests passed; compile and module imports passed. This is not a substitute for validation on Termux.
