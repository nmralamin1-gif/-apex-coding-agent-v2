"""Durable, read-only snapshots of an orchestrated task workflow."""
import json
from apex.memory.database import transaction, utc_now


class WorkflowRepository:
    VALID_STATUSES = {"active", "waiting_approval", "completed", "failed", "cancelled"}

    def save(self, task_id, status, iteration=0, tool_call_count=0,
             pending_count=0, model=None, metadata=None, connection=None):
        if status not in self.VALID_STATUSES:
            raise ValueError("Invalid workflow status")
        for name, value in (("iteration", iteration), ("tool_call_count", tool_call_count), ("pending_count", pending_count)):
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"Invalid {name}")
        snapshot = {
            "status": status,
            "iteration": iteration,
            "tool_call_count": tool_call_count,
            "pending_count": pending_count,
            "model": model,
            "metadata": metadata or {},
        }
        encoded = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"), default=str)
        now = utc_now()
        def _write(db):
            if db.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone() is None:
                raise ValueError("Task not found")
            db.execute(
                """INSERT INTO workflow_snapshots(task_id, snapshot_json, version, created_at, updated_at)
                   VALUES (?, ?, 1, ?, ?)
                   ON CONFLICT(task_id) DO UPDATE SET
                     snapshot_json=excluded.snapshot_json,
                     version=workflow_snapshots.version + 1,
                     updated_at=excluded.updated_at""",
                (task_id, encoded, now, now),
            )

        if connection is not None:
            _write(connection)
            return {"task_id": task_id, "snapshot": snapshot}
        with transaction() as db:
            _write(db)
        return self.get(task_id)

    def get(self, task_id):
        with transaction() as db:
            row = db.execute("SELECT * FROM workflow_snapshots WHERE task_id = ?", (task_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["snapshot"] = json.loads(result.pop("snapshot_json"))
        return result

    def list_active(self, limit=100):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with transaction() as db:
            rows = db.execute(
                "SELECT * FROM workflow_snapshots ORDER BY updated_at DESC LIMIT ?", (limit,)
            ).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["snapshot"] = json.loads(item.pop("snapshot_json"))
            results.append(item)
        return results
