"""Provider-agnostic LLM client.

Any OpenAI-compatible Chat Completions endpoint works: a local Ollama server
(no key), Groq, OpenRouter, Google Gemini's OpenAI-compatible endpoint, or
OpenAI itself. Configuration comes only from environment variables; no key is
ever stored in the repository.
"""
from __future__ import annotations

import json
import os
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

PRESETS: dict[str, dict[str, str]] = {
    "ollama": {"base_url": "http://localhost:11434/v1", "model": "llama3.1:8b"},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "model": "llama-3.1-8b-instant"},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "model": "meta-llama/llama-3.1-8b-instruct:free"},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gemini-2.0-flash"},
    "openai": {"base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini"},
}

RETRYABLE = {408, 409, 425, 429, 500, 502, 503, 504}


class LLMError(RuntimeError):
    """Raised when the provider cannot produce a usable answer."""


class LLMClient(Protocol):
    name: str

    def complete_json(self, system: str, user: str, temperature: float = 0.2) -> dict[str, Any]: ...


def extract_json(text: str) -> dict[str, Any]:
    """Parse a JSON object from a model reply, tolerating code fences and chatter."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise LLMError("No JSON object found in model reply") from None
        try:
            obj = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMError(f"Invalid JSON from model: {exc}") from None
    if not isinstance(obj, dict):
        raise LLMError("Model reply is JSON but not an object")
    return obj


@dataclass
class OpenAICompatibleClient:
    base_url: str
    model: str
    api_key: str | None = None
    timeout_s: float = 60.0
    max_retries: int = 3
    json_mode: bool = True
    transport: httpx.BaseTransport | None = None  # injectable for tests
    sleep: Any = field(default=time.sleep, repr=False)

    @property
    def name(self) -> str:
        return f"{self.model} @ {self.base_url}"

    def _client(self) -> httpx.Client:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return httpx.Client(base_url=self.base_url.rstrip("/"), headers=headers,
                            timeout=self.timeout_s, transport=self.transport)

    def complete_json(self, system: str, user: str, temperature: float = 0.2) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": temperature,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}

        last_err: Exception | None = None
        with self._client() as client:
            for attempt in range(self.max_retries + 1):
                try:
                    resp = client.post("/chat/completions", json=payload)
                except httpx.TransportError as exc:  # network blip, timeout
                    last_err = exc
                else:
                    if resp.status_code == 400 and self.json_mode and "response_format" in resp.text:
                        # Some providers reject JSON mode; retry once without it.
                        payload.pop("response_format", None)
                        self.json_mode = False
                        continue
                    if resp.status_code in RETRYABLE:
                        last_err = LLMError(f"HTTP {resp.status_code}")
                        delay = _retry_after(resp) or (2 ** attempt + random.random())
                        if attempt < self.max_retries:
                            self.sleep(min(delay, 30))
                        continue
                    if resp.status_code >= 400:
                        raise LLMError(f"HTTP {resp.status_code}: {resp.text[:300]}")
                    try:
                        content = resp.json()["choices"][0]["message"]["content"]
                    except (KeyError, IndexError, ValueError) as exc:
                        raise LLMError(f"Unexpected response shape: {exc}") from None
                    return extract_json(content or "")
                if attempt < self.max_retries:
                    self.sleep(min(2 ** attempt + random.random(), 30))
        raise LLMError(f"Provider failed after {self.max_retries + 1} attempts: {last_err}")


def _retry_after(resp: httpx.Response) -> float | None:
    value = resp.headers.get("retry-after")
    try:
        return float(value) if value else None
    except ValueError:
        return None


def client_from_env() -> OpenAICompatibleClient | None:
    """Build a client from ADAPTA_* env vars, or return None for offline mode."""
    preset = os.getenv("ADAPTA_LLM_PRESET", "").strip().lower()
    base = os.getenv("ADAPTA_LLM_BASE_URL") or PRESETS.get(preset, {}).get("base_url")
    model = os.getenv("ADAPTA_LLM_MODEL") or PRESETS.get(preset, {}).get("model")
    key = os.getenv("ADAPTA_LLM_API_KEY") or None
    if not base or not model:
        return None
    timeout = float(os.getenv("ADAPTA_LLM_TIMEOUT", "60"))
    return OpenAICompatibleClient(base_url=base, model=model, api_key=key, timeout_s=timeout)
