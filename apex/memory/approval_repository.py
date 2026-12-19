import hashlib
import json
import uuid

from datetime import datetime, timedelta, timezone

from apex.memory.database import get_connection


class ApprovalRepository:
    DEFAULT_TTL_SECONDS = 300

    @staticmethod
    def _now():
        return datetime.now(timezone.utc)

    @staticmethod
    def _timestamp(value):
        return value.isoformat(timespec="microseconds")

    @staticmethod
    def _canonical_json(arguments):
        return json.dumps(
            arguments,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )

    @classmethod
    def arguments_hash(cls, arguments):
        payload = cls._canonical_json(arguments)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @staticmethod
    def _row_dict(row):
        return dict(row) if row else None

    def create(
        self,
        task_id,
        tool_name,
        arguments,
        ttl_seconds=None,
    ):
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a dictionary")

        if not isinstance(tool_name, str) or not tool_name.strip():
            raise ValueError("Invalid tool name")

        ttl = (
            ttl_seconds
            if ttl_seconds is not None
            else self.DEFAULT_TTL_SECONDS
        )

        if not isinstance(ttl, int) or ttl < 1 or ttl > 86400:
            raise ValueError("TTL must be between 1 and 86400 seconds")

        now = self._now()
        created_at = self._timestamp(now)
        expires_at = self._timestamp(
            now + timedelta(seconds=ttl)
        )

        arguments_json = self._canonical_json(arguments)
        arguments_hash = self.arguments_hash(arguments)
        request_id = str(uuid.uuid4())

        db = get_connection()

        try:
            db.execute("BEGIN IMMEDIATE")

            existing = db.execute(
                """
                SELECT *
                FROM approval_requests
                WHERE task_id = ?
                  AND tool_name = ?
                  AND arguments_hash = ?
                  AND status = 'pending'
                  AND expires_at > ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (
                    task_id,
                    tool_name,
                    arguments_hash,
                    created_at,
                ),
            ).fetchone()

            if existing:
                db.commit()
                return self._row_dict(existing)

            db.execute(
                """
                INSERT INTO approval_requests (
                    id,
                    task_id,
                    tool_name,
                    arguments_json,
                    arguments_hash,
                    status,
                    created_at,
                    expires_at
                )
                VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)
                """,
                (
                    request_id,
                    task_id,
                    tool_name,
                    arguments_json,
                    arguments_hash,
                    created_at,
                    expires_at,
                ),
            )

            db.commit()

            return self.get(request_id)

        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def get(self, request_id):
        db = get_connection()

        try:
            row = db.execute(
                """
                SELECT *
                FROM approval_requests
                WHERE id = ?
                """,
                (request_id,),
            ).fetchone()

            return self._row_dict(row)
        finally:
            db.close()

    def list_pending(self, task_id=None):
        db = get_connection()

        try:
            now = self._timestamp(self._now())

            db.execute(
                """
                UPDATE approval_requests
                SET status = 'expired'
                WHERE status = 'pending'
                  AND expires_at <= ?
                """,
                (now,),
            )
            db.commit()

            if task_id is None:
                rows = db.execute(
                    """
                    SELECT *
                    FROM approval_requests
                    WHERE status = 'pending'
                    ORDER BY created_at ASC
                    """
                ).fetchall()
            else:
                rows = db.execute(
                    """
                    SELECT *
                    FROM approval_requests
                    WHERE status = 'pending'
                      AND task_id = ?
                    ORDER BY created_at ASC
                    """,
                    (task_id,),
                ).fetchall()

            return [dict(row) for row in rows]
        finally:
            db.close()

    def list_actionable(self, task_id=None):
        """List unexpired approvals that can still be acted on or consumed."""
        db = get_connection()

        try:
            now = self._timestamp(self._now())
            db.execute("BEGIN IMMEDIATE")

            db.execute(
                """
                UPDATE approval_requests
                SET status = 'expired'
                WHERE status IN ('pending', 'approved')
                  AND expires_at <= ?
                """,
                (now,),
            )

            if task_id is None:
                rows = db.execute(
                    """
                    SELECT *
                    FROM approval_requests
                    WHERE status IN ('pending', 'approved')
                    ORDER BY created_at ASC
                    """
                ).fetchall()
            else:
                rows = db.execute(
                    """
                    SELECT *
                    FROM approval_requests
                    WHERE status IN ('pending', 'approved')
                      AND task_id = ?
                    ORDER BY created_at ASC
                    """,
                    (task_id,),
                ).fetchall()

            db.commit()
            return [dict(row) for row in rows]
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def decide(self, request_id, decision):
        if decision not in ("approved", "rejected"):
            raise ValueError("Decision must be approved or rejected")

        now = self._timestamp(self._now())
        db = get_connection()

        try:
            db.execute("BEGIN IMMEDIATE")

            row = db.execute(
                """
                SELECT *
                FROM approval_requests
                WHERE id = ?
                """,
                (request_id,),
            ).fetchone()

            if not row:
                db.commit()
                return None

            current = dict(row)

            if current["status"] != "pending":
                db.commit()
                return current

            if current["expires_at"] <= now:
                db.execute(
                    """
                    UPDATE approval_requests
                    SET status = 'expired'
                    WHERE id = ?
                      AND status = 'pending'
                    """,
                    (request_id,),
                )
                db.commit()
                return self.get(request_id)

            db.execute(
                """
                UPDATE approval_requests
                SET status = ?,
                    decided_at = ?
                WHERE id = ?
                  AND status = 'pending'
                """,
                (decision, now, request_id),
            )

            db.commit()
            return self.get(request_id)

        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def consume(self, request_id, tool_name, arguments, task_id=None):
        expected_hash = self.arguments_hash(arguments)
        now = self._timestamp(self._now())

        db = get_connection()

        try:
            db.execute("BEGIN IMMEDIATE")

            row = db.execute(
                """
                SELECT *
                FROM approval_requests
                WHERE id = ?
                """,
                (request_id,),
            ).fetchone()

            if not row:
                db.commit()
                return False

            current = dict(row)

            valid = (
                current["status"] == "approved"
                and current["tool_name"] == tool_name
                and current["arguments_hash"] == expected_hash
                and current["expires_at"] > now
                and (
                    task_id is None
                    or current["task_id"] == task_id
                )
            )

            if not valid:
                if (
                    current["status"] == "approved"
                    and current["expires_at"] <= now
                ):
                    db.execute(
                        """
                        UPDATE approval_requests
                        SET status = 'expired'
                        WHERE id = ?
                          AND status = 'approved'
                        """,
                        (request_id,),
                    )

                db.commit()
                return False

            cursor = db.execute(
                """
                UPDATE approval_requests
                SET status = 'consumed',
                    consumed_at = ?
                WHERE id = ?
                  AND status = 'approved'
                """,
                (now, request_id),
            )

            db.commit()
            return cursor.rowcount == 1

        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
