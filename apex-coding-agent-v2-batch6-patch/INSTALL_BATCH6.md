# Install Batch 6 — Termux

Run these commands in Termux. The patch only replaces the listed project files; it does not touch the original `~/apex-coding-agent` project.

```bash
cd ~/apex-coding-agent-v2 || exit 1

mkdir -p ~/backup-apex/batch6
cp apex/core/orchestrator.py apex/memory/session_repository.py apex/memory/workflow_repository.py ~/backup-apex/batch6/

unzip -o ~/storage/shared/Download/apex-coding-agent-v2-batch6-patch.zip \
  -d ~/apex-coding-agent-v2

python -m compileall -q apex tests
python tools/validate.py
```

Expected new test names:
- `test_session_and_workflow_commit_together`
- `test_workflow_write_failure_rolls_back_session_write`

Expected suite counts from the patch build:
- Unit: 209
- Integration: 2
- Security: 3
- Benchmark: 1

The Termux result is authoritative for the Android environment. If validation fails, send the complete output from `python tools/validate.py` (do not send `.env`, API keys, or tokens).
