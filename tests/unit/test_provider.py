import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from apex.providers.base import Message
from apex.providers.openai_compatible import (
    OpenAICompatibleProvider,
)
from apex.core.errors import ProviderError


class ProviderTests(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.messages = [
            Message(role="user", content="Hello Apex")
        ]

    async def test_generate(self):
        def handler(request):
            body = json.loads(request.content)

            self.assertEqual(body["model"], "test-model")
            self.assertEqual(body["stream"], False)
            self.assertEqual(
                request.headers["authorization"],
                "Bearer test-secret",
            )

            return httpx.Response(
                200,
                json={
                    "model": "test-model",
                    "choices": [{
                        "message": {
                            "role": "assistant",
                            "content": "Hello from model",
                        },
                        "finish_reason": "stop",
                    }],
                    "usage": {
                        "prompt_tokens": 10,
                        "completion_tokens": 5,
                        "total_tokens": 15,
                    },
                },
            )

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )

        provider = OpenAICompatibleProvider(
            api_key="test-secret",
            base_url="https://test.local/v1",
            model="test-model",
            retries=0,
            client=client,
        )

        result = await provider.generate(self.messages)

        self.assertEqual(result.content, "Hello from model")
        self.assertEqual(result.model, "test-model")
        self.assertEqual(result.usage["total_tokens"], 15)
        self.assertEqual(result.finish_reason, "stop")

        await client.aclose()

    async def test_stream(self):
        events = [
            {
                "choices": [{
                    "delta": {"content": "Hello "},
                }]
            },
            {
                "choices": [{
                    "delta": {"content": "Apex"},
                }]
            },
            {
                "choices": [],
                "usage": {
                    "prompt_tokens": 4,
                    "completion_tokens": 2,
                    "total_tokens": 6,
                },
            },
        ]

        content = "".join(
            f"data: {json.dumps(event)}\n\n"
            for event in events
        ) + "data: [DONE]\n\n"

        def handler(request):
            return httpx.Response(
                200,
                content=content.encode(),
                headers={"content-type": "text/event-stream"},
            )

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )

        provider = OpenAICompatibleProvider(
            base_url="https://test.local/v1",
            model="test-model",
            retries=0,
            client=client,
        )

        chunks = [
            chunk
            async for chunk in provider.stream(self.messages)
        ]

        self.assertEqual("".join(chunks), "Hello Apex")
        self.assertEqual(provider.last_usage["total_tokens"], 6)

        await client.aclose()

    async def test_http_error(self):
        def handler(request):
            return httpx.Response(
                401,
                json={"error": {"message": "Unauthorized"}},
            )

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )

        provider = OpenAICompatibleProvider(
            base_url="https://test.local/v1",
            model="test-model",
            retries=0,
            client=client,
        )

        with self.assertRaises(ProviderError) as context:
            await provider.generate(self.messages)

        self.assertIn("401", str(context.exception))
        self.assertNotIn("test-secret", str(context.exception))

        await client.aclose()


    async def test_retry_after_header_is_honored_for_generate(self):
        calls = {"count": 0}

        def handler(request):
            calls["count"] += 1
            if calls["count"] == 1:
                return httpx.Response(
                    429,
                    headers={"Retry-After": "3"},
                    json={"error": "rate limited"},
                )
            return httpx.Response(
                200,
                json={
                    "model": "test-model",
                    "choices": [{
                        "message": {"role": "assistant", "content": "ok"},
                        "finish_reason": "stop",
                    }],
                },
            )

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )
        provider = OpenAICompatibleProvider(
            base_url="https://test.local/v1",
            model="test-model",
            retries=1,
            client=client,
        )

        with patch(
            "apex.providers.openai_compatible.asyncio.sleep",
            new=AsyncMock(),
        ) as sleep:
            result = await provider.generate(self.messages)

        self.assertEqual(result.content, "ok")
        self.assertEqual(calls["count"], 2)
        sleep.assert_awaited_once_with(3.0)
        await client.aclose()

    async def test_retry_after_is_bounded(self):
        response = httpx.Response(
            429,
            headers={"Retry-After": "999"},
        )
        self.assertEqual(
            OpenAICompatibleProvider._retry_delay(response, 0),
            30,
        )

    async def test_invalid_json_response_is_rejected_without_retry(self):
        calls = {"count": 0}

        def handler(request):
            calls["count"] += 1
            return httpx.Response(200, content=b"not-json")

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )
        provider = OpenAICompatibleProvider(
            base_url="https://test.local/v1",
            model="test-model",
            retries=2,
            client=client,
        )

        with self.assertRaises(ProviderError) as context:
            await provider.generate(self.messages)

        self.assertIn("invalid JSON", str(context.exception))
        self.assertEqual(calls["count"], 1)
        await client.aclose()

    async def test_invalid_response_structure_is_rejected(self):
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={"choices": []})
            )
        )
        provider = OpenAICompatibleProvider(
            base_url="https://test.local/v1",
            model="test-model",
            retries=0,
            client=client,
        )

        with self.assertRaises(ProviderError):
            await provider.generate(self.messages)

        await client.aclose()

    async def test_stream_is_text_only_and_does_not_send_tools(self):
        events = [{
            "choices": [{
                "delta": {
                    "content": "text",
                    "tool_calls": [{"index": 0, "id": "call_1"}],
                }
            }]
        }]
        body = "".join(
            f"data: {json.dumps(event)}\n\n" for event in events
        ) + "data: [DONE]\n\n"

        def handler(request):
            payload = json.loads(request.content)
            self.assertTrue(payload["stream"])
            self.assertNotIn("tools", payload)
            return httpx.Response(
                200,
                content=body.encode(),
                headers={"content-type": "text/event-stream"},
            )

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )
        provider = OpenAICompatibleProvider(
            base_url="https://test.local/v1",
            model="test-model",
            retries=0,
            client=client,
        )

        chunks = [chunk async for chunk in provider.stream(self.messages)]
        self.assertEqual(chunks, ["text"])
        await client.aclose()


    async def test_stream_retries_retryable_status_before_first_chunk(self):
        calls = {"count": 0}
        body = 'data: {"choices":[{"delta":{"content":"ready"}}]}\n\ndata: [DONE]\n\n'

        def handler(request):
            calls["count"] += 1
            if calls["count"] == 1:
                return httpx.Response(
                    503,
                    headers={"Retry-After": "2"},
                    json={"error": "temporarily unavailable"},
                )
            return httpx.Response(
                200,
                content=body.encode(),
                headers={"content-type": "text/event-stream"},
            )

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )
        provider = OpenAICompatibleProvider(
            base_url="https://test.local/v1",
            model="test-model",
            retries=1,
            client=client,
        )

        with patch(
            "apex.providers.openai_compatible.asyncio.sleep",
            new=AsyncMock(),
        ) as sleep:
            chunks = [chunk async for chunk in provider.stream(self.messages)]

        self.assertEqual(chunks, ["ready"])
        self.assertEqual(calls["count"], 2)
        sleep.assert_awaited_once_with(2.0)
        await client.aclose()

    async def test_invalid_stream_event_is_rejected(self):
        def handler(request):
            return httpx.Response(
                200,
                content=b"data: {broken-json}\n\ndata: [DONE]\n\n",
                headers={"content-type": "text/event-stream"},
            )

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )
        provider = OpenAICompatibleProvider(
            base_url="https://test.local/v1",
            model="test-model",
            retries=0,
            client=client,
        )

        with self.assertRaises(ProviderError):
            _ = [chunk async for chunk in provider.stream(self.messages)]

        await client.aclose()

    async def test_invalid_model(self):
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200)
            )
        )

        provider = OpenAICompatibleProvider(
            base_url="https://test.local/v1",
            model="",
            retries=0,
            client=client,
        )

        with self.assertRaises(ProviderError):
            await provider.generate(self.messages)

        await client.aclose()

    async def test_invalid_base_url(self):
        with self.assertRaises(ProviderError):
            OpenAICompatibleProvider(
                base_url="file:///etc/passwd",
                model="test-model",
            )
    async def test_generate_with_tool_call(self):
        def handler(request):
            body = json.loads(request.content)

            self.assertIn("tools", body)
            self.assertEqual(body["tool_choice"], "auto")

            return httpx.Response(
                200,
                json={
                    "model": "test-model",
                    "choices": [{
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [{
                                "id": "call_abc",
                                "type": "function",
                                "function": {
                                    "name": "search_files",
                                    "arguments": '{"query":"database"}',
                                },
                            }],
                        },
                        "finish_reason": "tool_calls",
                    }],
                },
            )

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )

        provider = OpenAICompatibleProvider(
            base_url="https://test.local/v1",
            model="test-model",
            retries=0,
            client=client,
        )

        result = await provider.generate(
            self.messages,
            tools=[{
                "type": "function",
                "function": {
                    "name": "search_files",
                    "description": "Search repository files",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string"},
                        },
                        "required": ["query"],
                    },
                },
            }],
            tool_choice="auto",
        )

        self.assertEqual(result.finish_reason, "tool_calls")
        self.assertEqual(len(result.tool_calls), 1)
        self.assertEqual(
            result.tool_calls[0].name,
            "search_files",
        )
        self.assertEqual(
            result.tool_calls[0].arguments["query"],
            "database",
        )

        await client.aclose()

if __name__ == "__main__":
    unittest.main()
