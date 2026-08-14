import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx

from app.schemas.dtos import AiMessage
from app.services.ai import AiClient


def _settings(model: str = "gpt-5.6-terra") -> SimpleNamespace:
    return SimpleNamespace(
        ai_provider="openai",
        ai_temperature=0.35,
        ai_max_tokens=128,
        openai_api_key="test-key",
        openai_base_url="https://api.openai.com/v1",
        openai_model=model,
    )


class OpenAiPayloadTests(unittest.TestCase):
    def test_gpt_5_6_family_uses_completion_tokens_without_temperature(self):
        messages = [AiMessage(role="user", content="hello")]

        for model in ("gpt-5.6", "gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna"):
            with self.subTest(model=model):
                payload = AiClient(_settings(model))._openai_payload(messages, stream=False)

                self.assertEqual(payload["max_completion_tokens"], 128)
                self.assertNotIn("max_tokens", payload)
                self.assertNotIn("temperature", payload)

    def test_other_models_keep_legacy_compatible_parameters(self):
        messages = [AiMessage(role="user", content="hello")]

        payload = AiClient(_settings("gpt-4o-mini"))._openai_payload(messages, stream=False)

        self.assertEqual(payload["max_tokens"], 128)
        self.assertEqual(payload["temperature"], 0.35)
        self.assertNotIn("max_completion_tokens", payload)

    @patch("app.services.ai.httpx.post")
    def test_complete_sends_one_model_specific_request(self, post: Mock):
        response = Mock()
        response.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
        post.return_value = response

        result = AiClient(_settings()).complete([AiMessage(role="user", content="hello")])

        self.assertEqual(result, "ok")
        post.assert_called_once()
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["max_completion_tokens"], 128)
        self.assertNotIn("temperature", payload)

    @patch("app.services.ai.httpx.post")
    def test_complete_does_not_retry_failed_request(self, post: Mock):
        request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
        failed_response = httpx.Response(400, request=request)
        response = Mock()
        response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "bad request",
            request=request,
            response=failed_response,
        )
        post.return_value = response

        with self.assertRaises(httpx.HTTPStatusError):
            AiClient(_settings()).complete([AiMessage(role="user", content="hello")])

        post.assert_called_once()


class _FakeStreamResponse:
    def __init__(self):
        self.lines = (
            'data: {"choices":[{"delta":{"content":"你"}}]}',
            'data: {"choices":[{"delta":{"content":"好"}}]}',
            "data: [DONE]",
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False

    def raise_for_status(self):
        return None

    async def aiter_lines(self):
        for line in self.lines:
            yield line


class _FakeAsyncClient:
    def __init__(self):
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False

    def stream(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return _FakeStreamResponse()


class OpenAiStreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_stream_sends_one_model_specific_request(self):
        fake_client = _FakeAsyncClient()
        with patch("app.services.ai.httpx.AsyncClient", return_value=fake_client):
            tokens = [
                token
                async for token in AiClient(_settings()).stream(
                    [AiMessage(role="user", content="hello")]
                )
            ]

        self.assertEqual(tokens, ["你", "好"])
        self.assertEqual(len(fake_client.calls), 1)
        payload = fake_client.calls[0][2]["json"]
        self.assertEqual(payload["max_completion_tokens"], 128)
        self.assertNotIn("temperature", payload)


if __name__ == "__main__":
    unittest.main()
