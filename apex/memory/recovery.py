import json

from apex.memory.database import transaction, utc_now


def recover_interrupted_tasks():
    """
    Recover tasks conservatively after an application restart.

    Valid pending or approved approvals remain resumable.
    Unverifiable running tasks are failed, never replayed automatically.
    Executing tool calls are marked interrupted.
    """
    now = utc_now()
    recovered = 0

    with transaction() as db:
        # A process stopped while a tool was executing.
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
        interrupted_executions = cursor.rowcount

        rows = db.execute(
            """
            SELECT id, status
            FROM tasks
            WHERE status IN ('running', 'waiting_tool')
            """
        ).fetchall()

        for row in rows:
            task_id = row["id"]

            # Parent workflow tasks do not own an agent session. Preserve a
            # parent only when its child is verifiably waiting on an approval;
            # otherwise fail closed rather than replaying a possibly executed
            # coding step after a crash.
            parent_workflow = db.execute(
                "SELECT status, child_task_id FROM autonomous_workflows WHERE task_id = ?",
                (task_id,),
            ).fetchone()
            if parent_workflow is not None:
                child = None
                if parent_workflow["child_task_id"]:
                    child = db.execute(
                        "SELECT status FROM tasks WHERE id = ?",
                        (parent_workflow["child_task_id"],),
                    ).fetchone()
                if (parent_workflow["status"] == "waiting_approval"
                        and child is not None
                        and child["status"] == "waiting_tool"):
                    continue
                db.execute(
                    "UPDATE autonomous_workflows SET status='failed', updated_at=? WHERE task_id=?",
                    (now, task_id),
                )
                db.execute(
                    "UPDATE tasks SET status='failed', updated_at=? WHERE id=?",
                    (now, task_id),
                )
                db.execute(
                    "INSERT INTO task_events(task_id,event_type,payload,created_at) VALUES(?,?,?,?)",
                    (task_id, "autonomous_workflow_interrupted",
                     json.dumps({"reason":"restart_during_non_resumable_step"}), now),
                )
                recovered += 1
                continue

            session = db.execute(
                """
                SELECT status, pending_calls_json, iteration, tool_call_count, model
                FROM agent_sessions
                WHERE task_id = ?
                """,
                (task_id,),
            ).fetchone()

            # Preserve only a verifiable pending approval.
            approval_is_valid = False

            if (
                row["status"] == "waiting_tool"
                and session is not None
                and session["status"] == "waiting_approval"
            ):
                try:
                    pending_calls = json.loads(
                        session["pending_calls_json"] or "[]"
                    )

                    if pending_calls:
                        call = pending_calls[0]
                        approval_id = call.get("approval_id")
                        tool_call_id = call.get("id")
                        tool_name = call.get("name")

                        if approval_id and tool_call_id and tool_name:
                            approval = db.execute(
                                """
                                SELECT id
                                FROM approval_requests
                                WHERE id = ?
                                  AND task_id = ?
                                  AND tool_name = ?
                                  AND status IN ('pending', 'approved')
                                  AND expires_at > ?
                                """,
                                (
                                    approval_id,
                                    task_id,
                                    tool_name,
                                    now,
                                ),
                            ).fetchone()

                            execution = db.execute(
                                """
                                SELECT id
                                FROM tool_executions
                                WHERE task_id = ?
                                  AND tool_call_id = ?
                                  AND tool_name = ?
                                  AND approval_id = ?
                                  AND status = 'pending'
                                """,
                                (
                                    task_id,
                                    tool_call_id,
                                    tool_name,
                                    approval_id,
                                ),
                            ).fetchone()

                            approval_is_valid = (
                                approval is not None
                                and execution is not None
                            )

                except (TypeError, ValueError, AttributeError):
                    approval_is_valid = False

            if approval_is_valid:
                pending_count = len(pending_calls)
                snapshot = {
                    "status": "waiting_approval",
                    "iteration": session["iteration"],
                    "tool_call_count": session["tool_call_count"],
                    "pending_count": pending_count,
                    "model": session["model"],
                    "metadata": {"recovered": True, "recovery_reason": "pending_approval_preserved"},
                }
                db.execute(
                    """INSERT INTO workflow_snapshots(task_id, snapshot_json, version, created_at, updated_at)
                    VALUES (?, ?, 1, ?, ?)
                    ON CONFLICT(task_id) DO UPDATE SET
                        snapshot_json=excluded.snapshot_json,
                        version=workflow_snapshots.version + 1, updated_at=excluded.updated_at""",
                    (task_id, json.dumps(snapshot, ensure_ascii=False), now, now),
                )
                continue

            # No safe automatic continuation is possible.
            db.execute(
                """
                UPDATE tasks
                SET status = 'failed', updated_at = ?
                WHERE id = ?
                """,
                (now, task_id),
            )

            if session is not None:
                db.execute(
                    """
                    UPDATE agent_sessions
                    SET status = 'failed', updated_at = ?
                    WHERE task_id = ?
                      AND status IN ('active', 'waiting_approval')
                    """,
                    (now, task_id),
                )

            try:
                pending_count = len(json.loads(session["pending_calls_json"] or "[]")) if session else 0
            except (TypeError, ValueError):
                pending_count = 0
            snapshot = {
                "status": "failed",
                "iteration": session["iteration"] if session else 0,
                "tool_call_count": session["tool_call_count"] if session else 0,
                "pending_count": pending_count,
                "model": session["model"] if session else None,
                "metadata": {"recovery_reason": "application_restart", "recovered": True},
            }
            db.execute(
                """INSERT INTO workflow_snapshots(task_id, snapshot_json, version, created_at, updated_at)
                VALUES (?, ?, 1, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    snapshot_json=excluded.snapshot_json,
                    version=workflow_snapshots.version + 1, updated_at=excluded.updated_at""",
                (task_id, json.dumps(snapshot, ensure_ascii=False), now, now),
            )

            db.execute(
                """
                INSERT INTO task_events (
                    task_id, event_type, payload, created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    task_id,
                    "task_recovery_required",
                    json.dumps(
                        {
                            "from": row["status"],
                            "to": "failed",
                            "reason": "application_restart",
                            "interrupted_executions": interrupted_executions,
                        },
                        ensure_ascii=False,
                    ),
                    now,
                ),
            )

            recovered += 1

    return recovered
