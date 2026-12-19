import json
import uuid

from apex.memory.database import transaction, utc_now
from apex.execution.state_machine import (
    TaskStatus,
    validate_transition,
)


class TaskNotFoundError(Exception):
    pass


class TaskRepository:

    def create(self, title, description=None, project_id=None):
        if not isinstance(title, str) or not title.strip():
            raise ValueError("Task title must not be empty")

        task_id = str(uuid.uuid4())
        now = utc_now()

        with transaction() as db:
            db.execute(
                """
                INSERT INTO tasks (
                    id, project_id, title, description,
                    status, iteration, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    task_id,
                    project_id,
                    title.strip(),
                    description,
                    TaskStatus.PENDING.value,
                    now,
                    now,
                ),
            )

            self._event(
                db,
                task_id,
                "task_created",
                {"status": TaskStatus.PENDING.value},
                now,
            )

            row = db.execute(
                "SELECT * FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()

        return dict(row)

    def get(self, task_id):
        with transaction() as db:
            row = db.execute(
                "SELECT * FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()

        return dict(row) if row else None

    def list_tasks(self, status=None, project_id=None, limit=100):
        if not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")

        query = "SELECT * FROM tasks WHERE 1=1"
        params = []

        if status is not None:
            status = TaskStatus(status).value
            query += " AND status = ?"
            params.append(status)

        if project_id is not None:
            query += " AND project_id = ?"
            params.append(project_id)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with transaction() as db:
            rows = db.execute(query, params).fetchall()

        return [dict(row) for row in rows]

    def transition(self, task_id, target, payload=None):
        now = utc_now()

        with transaction() as db:
            row = db.execute(
                "SELECT * FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()

            if row is None:
                raise TaskNotFoundError(task_id)

            current, target = validate_transition(
                row["status"],
                target,
            )

            db.execute(
                """
                UPDATE tasks
                SET status = ?, updated_at = ?
                WHERE id = ?
                """,
                (target.value, now, task_id),
            )

            self._event(
                db,
                task_id,
                "status_changed",
                {
                    "from": current.value,
                    "to": target.value,
                    "details": payload or {},
                },
                now,
            )

            updated = db.execute(
                "SELECT * FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()

        return dict(updated)

    def get_events(self, task_id, limit=200):
        if not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")

        with transaction() as db:
            rows = db.execute(
                """
                SELECT * FROM task_events
                WHERE task_id = ?
                ORDER BY id ASC
                LIMIT ?
                """,
                (task_id, limit),
            ).fetchall()

        events = []

        for row in rows:
            item = dict(row)
            try:
                item["payload"] = json.loads(item["payload"])
            except (TypeError, json.JSONDecodeError):
                item["payload"] = {}

            events.append(item)

        return events

    @staticmethod
    def _event(db, task_id, event_type, payload, created_at):
        db.execute(
            """
            INSERT INTO task_events (
                task_id, event_type, payload, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                task_id,
                event_type,
                json.dumps(payload, ensure_ascii=False),
                created_at,
            ),
        )
