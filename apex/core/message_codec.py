from apex.providers.base import Message


def message_to_dict(message):
    if not isinstance(message, Message):
        raise TypeError("Expected Message instance")

    return {
        "role": message.role,
        "content": message.content,
        "tool_calls": message.tool_calls,
        "tool_call_id": message.tool_call_id,
        "name": message.name,
    }


def message_from_dict(data):
    if not isinstance(data, dict):
        raise TypeError("Message data must be a dictionary")

    allowed = {
        "role",
        "content",
        "tool_calls",
        "tool_call_id",
        "name",
    }

    if set(data) - allowed:
        raise ValueError("Unknown message fields")

    role = data.get("role")

    if not isinstance(role, str) or not role:
        raise ValueError("Invalid message role")

    content = data.get("content")
    if content is not None and not isinstance(content, str):
        raise ValueError("Invalid message content")

    tool_calls = data.get("tool_calls")
    if tool_calls is not None and not isinstance(tool_calls, list):
        raise ValueError("Invalid tool_calls")

    for call in tool_calls or []:
        if not isinstance(call, dict):
            raise ValueError("Invalid tool call entry")

    tool_call_id = data.get("tool_call_id")
    name = data.get("name")

    if tool_call_id is not None and not isinstance(tool_call_id, str):
        raise ValueError("Invalid tool_call_id")

    if name is not None and not isinstance(name, str):
        raise ValueError("Invalid message name")

    return Message(
        role=role,
        content=content,
        tool_calls=tool_calls,
        tool_call_id=tool_call_id,
        name=name,
    )


def history_to_dict(history):
    if not isinstance(history, list):
        raise TypeError("History must be a list")

    return [message_to_dict(message) for message in history]


def history_from_dict(data):
    if not isinstance(data, list):
        raise TypeError("History data must be a list")

    return [message_from_dict(item) for item in data]
