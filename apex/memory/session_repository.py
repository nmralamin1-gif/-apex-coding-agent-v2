import json

from apex.memory.database import get_connection, utc_now


VALID_SESSION_STATUSES = {
    "active",
    "waiting_approval",
    "completed",
    "failed",
    "cancelled",
}


class SessionRepository:

    @staticmethod
    def _serialize(value):
        return json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        )

    @staticmethod
    def _decode(row):
        if row is None:
            return None

        result = dict(row)
        result["history"] = json.loads(result.pop("history_json"))

        pending = result.pop("pending_calls_json")
        result["pending_calls"] = json.loads(pending) if pending else []

        return result

    def save(
        self,
        task_id,
        history,
        pending_calls=None,
        model=None,
        iteration=0,
        tool_call_count=0,
        status="active",
        task_status=None,
        connection=None,
    ):
        if status not in VALID_SESSION_STATUSES:
            raise ValueError("Invalid session status")

        if not isinstance(history, list):
            raise ValueError("history must be a list")

        if pending_calls is not None and not isinstance(pending_calls, list):
            raise ValueError("pending_calls must be a list")

        if (
            not isinstance(iteration, int)
            or isinstance(iteration, bool)
            or iteration < 0
        ):
            raise ValueError("Invalid iteration")

        if (
            not isinstance(tool_call_count, int)
            or isinstance(tool_call_count, bool)
            or tool_call_count < 0
        ):
            raise ValueError("Invalid tool_call_count")

        now = utc_now()
        history_json = self._serialize(history)
        pending_json = self._serialize(pending_calls or [])

        owns_connection = connection is None
        db = connection or get_connection()

        try:
            if owns_connection:
                db.execute("BEGIN IMMEDIATE")

            task = db.execute(
                "SELECT id FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()

            if task is None:
                raise ValueError("Task not found")

            db.execute(
                """
                INSERT INTO agent_sessions (
                    task_id, history_json, pending_calls_json, model,
                    iteration, tool_call_count, status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    history_json = excluded.history_json,
                    pending_calls_json = excluded.pending_calls_json,
                    model = excluded.model,
                    iteration = excluded.iteration,
                    tool_call_count = excluded.tool_call_count,
                    status = excluded.status,
                    updated_at = excluded.updated_at
                """,
                (task_id, history_json, pending_json, model, iteration,
                 tool_call_count, status, now, now),
            )

            if task_status is not None:
                cursor = db.execute(
                    "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                    (task_status, now, task_id),
                )
                if cursor.rowcount != 1:
                    raise ValueError("Task status update failed")

            if owns_connection:
                db.commit()
        except Exception:
            if owns_connection:
                db.rollback()
            raise
        finally:
            if owns_connection:
                db.close()

        if owns_connection:
            return self.get(task_id)
        return {
            "task_id": task_id,
            "history": history,
            "pending_calls": pending_calls or [],
            "model": model,
            "iteration": iteration,
            "tool_call_count": tool_call_count,
            "status": status,
        }


    def get(self, task_id):
        db = get_connection()

        try:
            row = db.execute(
                "SELECT * FROM agent_sessions WHERE task_id = ?",
                (task_id,),
            ).fetchone()

            return self._decode(row)
        finally:
            db.close()

    def set_status(self, task_id, status):
        if status not in VALID_SESSION_STATUSES:
            raise ValueError("Invalid session status")

        db = get_connection()

        try:
            cursor = db.execute(
                """
                UPDATE agent_sessions
                SET status = ?, updated_at = ?
                WHERE task_id = ?
                """,
                (status, utc_now(), task_id),
            )
            db.commit()
            return cursor.rowcount == 1
        finally:
            db.close()

    def delete(self, task_id):
        db = get_connection()

        try:
            cursor = db.execute(
                "DELETE FROM agent_sessions WHERE task_id = ?",
                (task_id,),
            )
            db.commit()
            return cursor.rowcount == 1
        finally:
            db.close()
