from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import AsyncIterator


@dataclass
class Message:
    role: str
    content: str | None = None
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None
    name: str | None = None


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict = field(default_factory=dict)
    parse_error: str | None = None


@dataclass
class ModelResponse:
    content: str
    model: str
    usage: dict | None = None
    finish_reason: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)


class BaseProvider(ABC):

    @abstractmethod
    async def generate(
        self,
        messages: list[Message],
        model: str | None = None,
        temperature: float = 0.2,
        tools: list[dict] | None = None,
        tool_choice: str | dict | None = None,
    ) -> ModelResponse:
        raise NotImplementedError

    @abstractmethod
    async def stream(
        self,
        messages: list[Message],
        model: str | None = None,
        temperature: float = 0.2,
    ) -> AsyncIterator[str]:
        """Yield text deltas only. Tool-calling is handled by generate()."""
        raise NotImplementedError

    @abstractmethod
    async def close(self):
        raise NotImplementedError
