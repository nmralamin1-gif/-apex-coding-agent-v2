# Install Batch 6

1. Stop the Apex V2 server before replacing files.
2. Back up the files listed in the patch to a separate folder.
3. Extract `apex-coding-agent-v2-batch6-patch.zip` into the project root, preserving paths.
4. Run:

```bash
python -m compileall -q apex tests
python tools/validate.py
```

The patch does not include `.env`, API credentials, the production database, logs, workspace files, or the virtual environment. Keep the existing local configuration and database. The schema is unchanged in this batch.

If validation fails, stop the server and restore the backed-up files before restarting.
