import json

import httpx
import pytest

from adapta.llm import LLMError, OpenAICompatibleClient, extract_json


def _reply(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_extract_json_tolerates_fences_and_chatter():
    assert extract_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Here: {"b": [1,2]} thanks') == {"b": [1, 2]}
    with pytest.raises(LLMError):
        extract_json("no json here")


def test_retries_on_429_then_succeeds():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(429, headers={"retry-after": "0"})
        body = json.loads(request.content)
        assert body["response_format"] == {"type": "json_object"}
        return _reply('{"ok": true}')

    sleeps = []
    c = OpenAICompatibleClient("http://x/v1", "m", transport=httpx.MockTransport(handler), sleep=sleeps.append)
    assert c.complete_json("s", "u") == {"ok": True}
    assert calls["n"] == 3 and len(sleeps) == 2


def test_drops_json_mode_when_provider_rejects_it():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append("response_format" in body)
        if "response_format" in body:
            return httpx.Response(400, text="response_format not supported")
        return _reply('{"ok": 1}')

    c = OpenAICompatibleClient("http://x/v1", "m", transport=httpx.MockTransport(handler), sleep=lambda s: None)
    assert c.complete_json("s", "u") == {"ok": 1}
    assert seen == [True, False]


def test_gives_up_after_max_retries():
    c = OpenAICompatibleClient("http://x/v1", "m", max_retries=2, sleep=lambda s: None,
                               transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    with pytest.raises(LLMError):
        c.complete_json("s", "u")


def test_auth_header_only_when_key_present():
    headers = []

    def handler(request):
        headers.append(request.headers.get("authorization"))
        return _reply("{}")

    OpenAICompatibleClient("http://x/v1", "m", transport=httpx.MockTransport(handler)).complete_json("s", "u")
    OpenAICompatibleClient("http://x/v1", "m", api_key="k", transport=httpx.MockTransport(handler)).complete_json("s", "u")
    assert headers == [None, "Bearer k"]
