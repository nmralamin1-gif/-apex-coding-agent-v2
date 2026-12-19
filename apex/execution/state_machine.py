from enum import StrEnum

from apex.core.errors import ApexError


class TaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    WAITING_TOOL = "waiting_tool"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


TRANSITIONS = {
    TaskStatus.PENDING: {
        TaskStatus.RUNNING,
        TaskStatus.CANCELLED,
    },
    TaskStatus.RUNNING: {
        TaskStatus.WAITING_TOOL,
        TaskStatus.COMPLETED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.WAITING_TOOL: {
        TaskStatus.RUNNING,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.COMPLETED: set(),
    TaskStatus.FAILED: set(),
    TaskStatus.CANCELLED: set(),
}


class InvalidTransitionError(ApexError):
    pass


def validate_transition(current, target):
    try:
        current = TaskStatus(current)
        target = TaskStatus(target)
    except ValueError as exc:
        raise InvalidTransitionError("Unknown task status") from exc

    if target not in TRANSITIONS[current]:
        raise InvalidTransitionError(
            f"Transition not allowed: {current.value} -> {target.value}"
        )

    return current, target
