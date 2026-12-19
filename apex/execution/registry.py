import inspect
from dataclasses import dataclass
from typing import Callable

from apex.core.errors import (
    ApprovalRequired,
    ToolError,
    ToolNotFoundError,
    ToolValidationError,
)


VALID_PERMISSIONS = {"read", "write", "execute"}


@dataclass
class ToolDefinition:
    name: str
    description: str
    parameters: dict
    handler: Callable
    permission: str = "read"


class ToolRegistry:

    def __init__(
        self,
        approval_manager=None,
        execution_repository=None,
    ):
        self._tools = {}
        self.approval_manager = approval_manager
        self.execution_repository = execution_repository

    def register(self, tool: ToolDefinition):
        if (
            not isinstance(tool.name, str)
            or not tool.name
            or not tool.name.replace("_", "").isalnum()
        ):
            raise ToolValidationError("Invalid tool name")

        if tool.permission not in VALID_PERMISSIONS:
            raise ToolValidationError("Invalid tool permission")

        if not callable(tool.handler):
            raise ToolValidationError("Tool handler must be callable")

        if tool.name in self._tools:
            raise ToolValidationError(f"Duplicate tool: {tool.name}")

        self._tools[tool.name] = tool

    def get(self, name):
        tool = self._tools.get(name)

        if tool is None:
            raise ToolNotFoundError(f"Unknown tool: {name}")

        return tool

    def definitions(self):
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in self._tools.values()
        ]

    def _validate_value(self, value, schema, location):
        expected = schema.get("type")

        checks = {
            "string": lambda v: isinstance(v, str),
            "integer": lambda v: isinstance(v, int)
                and not isinstance(v, bool),
            "number": lambda v: isinstance(v, (int, float))
                and not isinstance(v, bool),
            "boolean": lambda v: isinstance(v, bool),
            "object": lambda v: isinstance(v, dict),
            "array": lambda v: isinstance(v, list),
        }

        if expected in checks and not checks[expected](value):
            raise ToolValidationError(
                f"{location} must be {expected}"
            )

        if expected in {"integer", "number"}:
            if "minimum" in schema and value < schema["minimum"]:
                raise ToolValidationError(f"{location} is below minimum")

            if "maximum" in schema and value > schema["maximum"]:
                raise ToolValidationError(f"{location} exceeds maximum")

        if expected == "string":
            if "minLength" in schema and len(value) < schema["minLength"]:
                raise ToolValidationError(f"{location} is too short")

            if "maxLength" in schema and len(value) > schema["maxLength"]:
                raise ToolValidationError(f"{location} is too long")

            if "enum" in schema and value not in schema["enum"]:
                raise ToolValidationError(
                    f"{location} has an invalid value"
                )

        if expected == "object":
            properties = schema.get("properties", {})
            required = schema.get("required", [])

            missing = set(required) - set(value)

            if missing:
                raise ToolValidationError(
                    f"{location} missing required fields: "
                    + ", ".join(sorted(missing))
                )

            if schema.get("additionalProperties") is False:
                unknown = set(value) - set(properties)

                if unknown:
                    raise ToolValidationError(
                        f"{location} contains unknown fields: "
                        + ", ".join(sorted(unknown))
                    )

            for key, item in value.items():
                if key in properties:
                    self._validate_value(
                        item,
                        properties[key],
                        f"{location}.{key}",
                    )

        if expected == "array":
            if "minItems" in schema and len(value) < schema["minItems"]:
                raise ToolValidationError(f"{location} has too few items")

            if "maxItems" in schema and len(value) > schema["maxItems"]:
                raise ToolValidationError(f"{location} has too many items")

            items = schema.get("items")

            if items:
                for index, item in enumerate(value):
                    self._validate_value(
                        item,
                        items,
                        f"{location}[{index}]",
                    )

    def validate(self, tool, arguments):
        if not isinstance(arguments, dict):
            raise ToolValidationError(
                "Tool arguments must be an object"
            )

        self._validate_value(
            arguments,
            tool.parameters,
            tool.name,
        )

    def _check_permission(
        self,
        tool,
        arguments,
        approval_id,
        task_id,
    ):
        if tool.permission == "read":
            return

        if not task_id:
            raise ToolValidationError(
                "task_id is required for write/execute tools"
            )

        if self.approval_manager is None:
            raise ApprovalRequired(
                f"Approval manager unavailable for tool: {tool.name}"
            )

        if approval_id is None:
            request_id = self.approval_manager.request(
                tool.name,
                arguments,
                task_id=task_id,
            )

            error = ApprovalRequired(
                f"Approval required for tool {tool.name}; "
                f"request_id={request_id}"
            )
            error.request_id = request_id
            raise error

        if not self.approval_manager.consume(
            approval_id,
            tool.name,
            arguments,
            task_id=task_id,
        ):
            raise ApprovalRequired(
                "Approval is invalid, expired, mismatched, "
                "or already consumed"
            )

    async def execute(
        self,
        name,
        arguments,
        approval_id=None,
        task_id=None,
        tool_call_id=None,
    ):
        tool = self.get(name)
        self.validate(tool, arguments)

        journal = self.execution_repository
        execution = None

        if journal is not None and task_id and tool_call_id:
            execution = journal.create(
                task_id=task_id,
                tool_call_id=tool_call_id,
                tool_name=name,
                arguments=arguments,
            )

            status = execution["status"]

            if status == "completed":
                return {
                    "ok": True,
                    "tool": name,
                    "result": execution["result"],
                    "replayed": True,
                }

            if status != "pending":
                raise ToolError(
                    f"Execution cannot resume from status: {status}"
                )

        try:
            self._check_permission(
                tool,
                arguments,
                approval_id,
                task_id,
            )
        except ApprovalRequired as exc:
            if execution is not None:
                request_id = getattr(exc, "request_id", None)

                if request_id:
                    journal.set_approval(
                        execution["id"],
                        request_id,
                    )
            raise

        if execution is not None:
            if not journal.start(execution["id"]):
                raise ToolError(
                    "Execution journal refused duplicate execution"
                )

        try:
            if inspect.iscoroutinefunction(tool.handler):
                result = await tool.handler(**arguments)
            else:
                # Synchronous handlers can perform filesystem or CPU work;
                # keep them off the API event loop.
                result = await __import__("asyncio").to_thread(
                    tool.handler, **arguments
                )
                if inspect.isawaitable(result):
                    result = await result

            output = {
                "ok": True,
                "tool": name,
                "result": result,
            }

            if execution is not None:
                if not journal.complete(execution["id"], output):
                    raise ToolError(
                        "Unable to persist execution result"
                    )

            return output

        except Exception as exc:
            if execution is not None:
                try:
                    journal.interrupt(
                        execution["id"],
                        f"Execution outcome uncertain: {type(exc).__name__}",
                    )
                except Exception:
                    pass

            if isinstance(exc, ToolError):
                raise

            raise ToolError(
                f"Tool execution failed: {name}"
            ) from exc

    def names(self):
        return list(self._tools)
