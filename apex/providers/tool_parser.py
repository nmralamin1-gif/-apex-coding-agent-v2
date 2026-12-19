import json

from apex.core.errors import ProviderError
from apex.providers.base import ToolCall


def parse_tool_calls(raw_calls):
    if raw_calls is None:
        return []

    if not isinstance(raw_calls, list):
        raise ProviderError("Invalid tool_calls structure")

    parsed = []

    for item in raw_calls:
        if not isinstance(item, dict):
            raise ProviderError("Invalid tool call entry")

        function = item.get("function")

        if not isinstance(function, dict):
            raise ProviderError("Missing tool function")

        call_id = item.get("id")
        name = function.get("name")
        raw_arguments = function.get("arguments", "{}")

        if not isinstance(call_id, str) or not call_id:
            raise ProviderError("Invalid tool call ID")

        if not isinstance(name, str) or not name:
            raise ProviderError("Invalid tool function name")

        parse_error = None
        if isinstance(raw_arguments, str):
            try:
                arguments = json.loads(raw_arguments)
            except json.JSONDecodeError:
                arguments = {}
                parse_error = "Tool arguments contain invalid JSON; return valid JSON object arguments."
        else:
            arguments = raw_arguments

        if not isinstance(arguments, dict):
            arguments = {}
            parse_error = "Tool arguments must be a JSON object; return valid object arguments."

        parsed.append(
            ToolCall(
                id=call_id,
                name=name,
                arguments=arguments,
                parse_error=parse_error,
            )
        )

    return parsed
