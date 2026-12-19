from apex.core.errors import ToolValidationError
from apex.memory.approval_repository import ApprovalRepository


class ApprovalManager:

    def __init__(self, repository=None):
        self.repository = repository or ApprovalRepository()

    def request(self, tool_name, arguments, task_id=None):
        if not task_id:
            raise ToolValidationError(
                "task_id is required for persistent approval"
            )

        request = self.repository.create(
            task_id=task_id,
            tool_name=tool_name,
            arguments=arguments,
        )

        return request["id"]

    def approve(self, request_id):
        request = self.repository.decide(
            request_id,
            "approved",
        )

        if request is None:
            raise ToolValidationError(
                "Approval request not found"
            )

        if request["status"] != "approved":
            raise ToolValidationError(
                f"Approval cannot be approved: {request['status']}"
            )

        return {
            "request_id": request_id,
            "status": "approved",
            "tool": request["tool_name"],
            "task_id": request["task_id"],
        }

    def reject(self, request_id):
        request = self.repository.decide(
            request_id,
            "rejected",
        )

        if request is None:
            raise ToolValidationError(
                "Approval request not found"
            )

        if request["status"] != "rejected":
            raise ToolValidationError(
                f"Approval cannot be rejected: {request['status']}"
            )

        return {
            "request_id": request_id,
            "status": "rejected",
            "task_id": request["task_id"],
        }

    def consume(
        self,
        request_id,
        tool_name,
        arguments,
        task_id=None,
    ):
        return self.repository.consume(
            request_id,
            tool_name,
            arguments,
            task_id=task_id,
        )

    def actionable(self, task_id=None):
        requests = self.repository.list_actionable(task_id)

        return [
            {
                "request_id": item["id"],
                "task_id": item["task_id"],
                "tool": item["tool_name"],
                "status": item["status"],
                "expires_at": item["expires_at"],
            }
            for item in requests
        ]

    def pending(self, task_id=None):
        requests = self.repository.list_pending(task_id)

        return [
            {
                "request_id": item["id"],
                "task_id": item["task_id"],
                "tool": item["tool_name"],
                "status": item["status"],
                "arguments": item["arguments_json"],
                "expires_at": item["expires_at"],
            }
            for item in requests
        ]
