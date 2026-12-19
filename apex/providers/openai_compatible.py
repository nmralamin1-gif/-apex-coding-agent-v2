import asyncio
import json
import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import AsyncIterator

import httpx

from apex.core.config import settings
from apex.core.errors import ProviderError
from apex.providers.base import (
    BaseProvider,
    Message,
    ModelResponse,
)
from apex.providers.tool_parser import parse_tool_calls

logger = logging.getLogger("apex.provider")


class OpenAICompatibleProvider(BaseProvider):

    RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}

    def __init__(
        self,
        api_key=None,
        base_url=None,
        model=None,
        timeout=None,
        retries=None,
        client=None,
    ):
        self.api_key = api_key if api_key is not None else settings.api_key
        self.base_url = (
            base_url if base_url is not None else settings.api_base_url
        ).rstrip("/")

        self.model = model or settings.model_name
        self.timeout = timeout or settings.provider_timeout
        self.retries = (
            settings.provider_retries if retries is None else retries
        )

        self._owns_client = client is None
        self.client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
        )

        self.last_usage = None

        if not self.base_url:
            raise ProviderError("Provider base URL is missing")

        if not settings.validate_provider_url() and base_url is None:
            raise ProviderError("Invalid configured provider URL")

        if base_url is not None:
            from urllib.parse import urlsplit

            parsed = urlsplit(base_url)

            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                raise ProviderError("Invalid provider URL")

    @property
    def endpoint(self):
        if self.base_url.endswith("/chat/completions"):
            return self.base_url

        return self.base_url + "/chat/completions"

    def _headers(self):
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        return headers

    def _payload(
        self,
        messages,
        model,
        temperature,
        stream=False,
        tools=None,
        tool_choice=None,
    ):
        selected_model = model or self.model

        if not selected_model:
            raise ProviderError("Model name is missing")

        if not messages:
            raise ProviderError("Messages cannot be empty")

        serialized_messages = []

        for message in messages:
            item = {"role": message.role}

            if message.content is not None:
                item["content"] = message.content

            if message.tool_calls is not None:
                item["tool_calls"] = message.tool_calls

            if message.tool_call_id is not None:
                item["tool_call_id"] = message.tool_call_id

            if message.name is not None:
                item["name"] = message.name

            serialized_messages.append(item)

        payload = {
            "model": selected_model,
            "messages": serialized_messages,
            "temperature": temperature,
            "stream": stream,
        }

        if tools:
            payload["tools"] = tools

        if tool_choice is not None:
            payload["tool_choice"] = tool_choice

        if stream:
            payload["stream_options"] = {
                "include_usage": True
            }

        return payload

    @staticmethod
    def _usage(data):
        usage = data.get("usage")

        if not isinstance(usage, dict):
            return None

        return {
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
        }

    @staticmethod
    def _retryable(exc):
        if isinstance(exc, httpx.HTTPStatusError):
            return exc.response.status_code in (
                OpenAICompatibleProvider.RETRYABLE_STATUS
            )

        return isinstance(
            exc,
            (
                httpx.TimeoutException,
                httpx.NetworkError,
            ),
        )

    @staticmethod
    def _retry_delay(response, attempt):
        """Return a bounded Retry-After delay, falling back to backoff."""
        fallback = min(2 ** attempt, 8)
        if response is None:
            return fallback

        value = response.headers.get("Retry-After")
        if not value:
            return fallback

        try:
            delay = float(value.strip())
        except (TypeError, ValueError):
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                delay = (retry_at - datetime.now(timezone.utc)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                return fallback

        if delay < 0:
            return 0
        return min(delay, 30)

    async def _request_json(self, payload):
        for attempt in range(self.retries + 1):
            try:
                response = await self.client.post(
                    self.endpoint,
                    headers=self._headers(),
                    json=payload,
                )

                response.raise_for_status()
                return response.json()

            except (httpx.HTTPError, ValueError) as exc:
                retryable = (
                    isinstance(exc, httpx.HTTPError)
                    and self._retryable(exc)
                )

                if retryable and attempt < self.retries:
                    response = (
                        exc.response
                        if isinstance(exc, httpx.HTTPStatusError)
                        else None
                    )
                    delay = self._retry_delay(response, attempt)
                    logger.warning(
                        "Provider request failed; retrying attempt=%s",
                        attempt + 1,
                    )
                    await asyncio.sleep(delay)
                    continue

                if isinstance(exc, httpx.HTTPStatusError):
                    status = exc.response.status_code
                    raise ProviderError(
                        f"Provider returned HTTP {status}"
                    ) from exc

                if isinstance(exc, httpx.TimeoutException):
                    raise ProviderError(
                        "Provider request timed out"
                    ) from exc

                if isinstance(exc, httpx.HTTPError):
                    raise ProviderError(
                        "Provider network request failed"
                    ) from exc

                raise ProviderError(
                    "Provider returned invalid JSON"
                ) from exc

        raise ProviderError("Provider retry limit exceeded")

    async def generate(
        self,
        messages: list[Message],
        model: str | None = None,
        temperature: float = 0.2,
        tools: list[dict] | None = None,
        tool_choice: str | dict | None = None,
    ) -> ModelResponse:

        payload = self._payload(
            messages,
            model,
            temperature,
            tools=tools,
            tool_choice=tool_choice,
        )

        data = await self._request_json(payload)

        try:
            choice = data["choices"][0]
            assistant_message = choice["message"]

            content = assistant_message.get("content") or ""

            if not isinstance(content, str):
                raise ValueError("Invalid content")

            tool_calls = parse_tool_calls(
                assistant_message.get("tool_calls")
            )

            selected_model = data.get("model") or model or self.model

            self.last_usage = self._usage(data)

            return ModelResponse(
                content=content,
                model=selected_model,
                usage=self.last_usage,
                finish_reason=choice.get("finish_reason"),
                tool_calls=tool_calls,
            )

        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProviderError(
                "Provider response has an invalid structure"
            ) from exc

    async def stream(
        self,
        messages: list[Message],
        model: str | None = None,
        temperature: float = 0.2,
    ) -> AsyncIterator[str]:
        """Stream text deltas only; tool execution uses generate()."""

        payload = self._payload(
            messages, model, temperature, stream=True
        )

        self.last_usage = None

        for attempt in range(self.retries + 1):
            emitted = False

            try:
                async with self.client.stream(
                    "POST",
                    self.endpoint,
                    headers=self._headers(),
                    json=payload,
                ) as response:

                    response.raise_for_status()

                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue

                        raw = line[5:].strip()

                        if not raw:
                            continue

                        if raw == "[DONE]":
                            return

                        try:
                            event = json.loads(raw)
                        except json.JSONDecodeError as exc:
                            raise ProviderError(
                                "Invalid streaming event"
                            ) from exc

                        usage = self._usage(event)
                        if usage is not None:
                            self.last_usage = usage

                        choices = event.get("choices", [])

                        for choice in choices:
                            delta = choice.get("delta") or {}
                            content = delta.get("content")

                            if isinstance(content, str) and content:
                                emitted = True
                                yield content

                return

            except httpx.HTTPError as exc:
                if (
                    self._retryable(exc)
                    and not emitted
                    and attempt < self.retries
                ):
                    await asyncio.sleep(
                        self._retry_delay(
                            exc.response
                            if isinstance(exc, httpx.HTTPStatusError)
                            else None,
                            attempt,
                        )
                    )
                    continue

                if isinstance(exc, httpx.HTTPStatusError):
                    raise ProviderError(
                        f"Provider returned HTTP {exc.response.status_code}"
                    ) from exc

                if isinstance(exc, httpx.TimeoutException):
                    raise ProviderError(
                        "Provider stream timed out"
                    ) from exc

                raise ProviderError(
                    "Provider streaming connection failed"
                ) from exc

    async def close(self):
        if self._owns_client:
            await self.client.aclose()
