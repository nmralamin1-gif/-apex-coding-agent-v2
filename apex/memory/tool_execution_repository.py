import hashlib
import json
import uuid

from apex.memory.database import get_connection, utc_now


VALID_STATUSES = {
    "pending",
    "executing",
    "completed",
    "rejected",
    "interrupted",
}


class ToolExecutionRepository:

    @staticmethod
    def _canonical_json(value):
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )

    @classmethod
    def _hash_arguments(cls, arguments):
        payload = cls._canonical_json(arguments)
        return hashlib.sha256(
            payload.encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _decode(row):
        if row is None:
            return None

        result = dict(row)

        if result.get("result_json") is not None:
            result["result"] = json.loads(
                result.pop("result_json")
            )
        else:
            result.pop("result_json", None)
            result["result"] = None

        result["arguments"] = json.loads(
            result.pop("arguments_json")
        )

        return result

    def create(
        self,
        task_id,
        tool_call_id,
        tool_name,
        arguments,
    ):
        if not all(
            isinstance(value, str) and value.strip()
            for value in (task_id, tool_call_id, tool_name)
        ):
            raise ValueError("Invalid execution identity")

        if not isinstance(arguments, dict):
            raise ValueError("Arguments must be an object")

        now = utc_now()
        execution_id = str(uuid.uuid4())
        arguments_json = self._canonical_json(arguments)
        arguments_hash = self._hash_arguments(arguments)

        db = get_connection()

        try:
            db.execute("BEGIN IMMEDIATE")

            existing = db.execute(
                """
                SELECT *
                FROM tool_executions
                WHERE task_id = ?
                  AND tool_call_id = ?
                """,
                (task_id, tool_call_id),
            ).fetchone()

            if existing:
                current = dict(existing)

                if (
                    current["tool_name"] != tool_name
                    or current["arguments_hash"] != arguments_hash
                ):
                    raise ValueError(
                        "Tool call identity collision"
                    )

                db.commit()
                return self._decode(existing)

            db.execute(
                """
                INSERT INTO tool_executions (
                    id,
                    task_id,
                    tool_call_id,
                    tool_name,
                    arguments_json,
                    arguments_hash,
                    status,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)
                """,
                (
                    execution_id,
                    task_id,
                    tool_call_id,
                    tool_name,
                    arguments_json,
                    arguments_hash,
                    now,
                    now,
                ),
            )

            row = db.execute(
                """
                SELECT *
                FROM tool_executions
                WHERE id = ?
                """,
                (execution_id,),
            ).fetchone()

            db.commit()
            return self._decode(row)

        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def get(self, execution_id):
        db = get_connection()

        try:
            row = db.execute(
                """
                SELECT *
                FROM tool_executions
                WHERE id = ?
                """,
                (execution_id,),
            ).fetchone()

            return self._decode(row)
        finally:
            db.close()

    def get_by_call(self, task_id, tool_call_id):
        db = get_connection()

        try:
            row = db.execute(
                """
                SELECT *
                FROM tool_executions
                WHERE task_id = ?
                  AND tool_call_id = ?
                """,
                (task_id, tool_call_id),
            ).fetchone()

            return self._decode(row)
        finally:
            db.close()

    def list_for_task(self, task_id):
        db = get_connection()

        try:
            rows = db.execute(
                """
                SELECT *
                FROM tool_executions
                WHERE task_id = ?
                ORDER BY created_at ASC
                """,
                (task_id,),
            ).fetchall()

            return [
                self._decode(row)
                for row in rows
            ]
        finally:
            db.close()

    def set_approval(self, execution_id, approval_id):
        if not isinstance(approval_id, str) or not approval_id:
            raise ValueError("Invalid approval ID")

        db = get_connection()

        try:
            db.execute("BEGIN IMMEDIATE")

            cursor = db.execute(
                """
                UPDATE tool_executions
                SET approval_id = ?,
                    updated_at = ?
                WHERE id = ?
                  AND status = 'pending'
                  AND (approval_id IS NULL OR approval_id = ?)
                """,
                (
                    approval_id,
                    utc_now(),
                    execution_id,
                    approval_id,
                ),
            )

            db.commit()
            return cursor.rowcount == 1

        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def start(self, execution_id):
        now = utc_now()
        db = get_connection()

        try:
            db.execute("BEGIN IMMEDIATE")

            cursor = db.execute(
                """
                UPDATE tool_executions
                SET status = 'executing',
                    started_at = ?,
                    updated_at = ?
                WHERE id = ?
                  AND status = 'pending'
                """,
                (now, now, execution_id),
            )

            db.commit()
            return cursor.rowcount == 1

        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def complete(self, execution_id, result):
        result_json = self._canonical_json(result)
        now = utc_now()
        db = get_connection()

        try:
            db.execute("BEGIN IMMEDIATE")

            cursor = db.execute(
                """
                UPDATE tool_executions
                SET status = 'completed',
                    result_json = ?,
                    error = NULL,
                    completed_at = ?,
                    updated_at = ?
                WHERE id = ?
                  AND status = 'executing'
                """,
                (
                    result_json,
                    now,
                    now,
                    execution_id,
                ),
            )

            db.commit()
            return cursor.rowcount == 1

        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def reject(self, execution_id, reason="Approval rejected"):
        now = utc_now()
        db = get_connection()

        try:
            db.execute("BEGIN IMMEDIATE")

            cursor = db.execute(
                """
                UPDATE tool_executions
                SET status = 'rejected',
                    error = ?,
                    completed_at = ?,
                    updated_at = ?
                WHERE id = ?
                  AND status = 'pending'
                """,
                (reason, now, now, execution_id),
            )

            db.commit()
            return cursor.rowcount == 1

        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def interrupt(self, execution_id, reason):
        now = utc_now()
        db = get_connection()

        try:
            db.execute("BEGIN IMMEDIATE")

            cursor = db.execute(
                """
                UPDATE tool_executions
                SET status = 'interrupted',
                    error = ?,
                    updated_at = ?
                WHERE id = ?
                  AND status = 'executing'
                """,
                (reason, now, execution_id),
            )

            db.commit()
            return cursor.rowcount == 1

        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def interrupt_all_executing(self):
        now = utc_now()
        db = get_connection()

        try:
            db.execute("BEGIN IMMEDIATE")

            cursor = db.execute(
                """
                UPDATE tool_executions
                SET status = 'interrupted',
                    error = 'Process stopped before execution was confirmed',
                    updated_at = ?
                WHERE status = 'executing'
                """,
                (now,),
            )

            db.commit()
            return cursor.rowcount

        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
