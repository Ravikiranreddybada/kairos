"""Gemini implementation of ``LLMClient`` over the ``generateContent`` REST API.

The agent speaks the Anthropic Messages shape; this module translates it both ways.
Assistant blocks keep Gemini's ``thoughtSignature``, which the API requires back
inside a tool loop.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

import httpx

from kairos.config import Settings
from kairos.llm.client import (
    LLMBadRequest,
    LLMResponse,
    LLMUnavailable,
    Tier,
    ToolCall,
    Usage,
    _cost,
    _record,
)

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_LOCAL_ID = "gm_"  # ids we made up; Gemini must not see them
_REFUSALS = {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}
_BROKEN = {"MALFORMED_FUNCTION_CALL", "MALFORMED_RESPONSE", "MISSING_THOUGHT_SIGNATURE"}


def _to_contents(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    names: dict[str, str] = {}  # tool_use id -> tool name
    contents: list[dict[str, Any]] = []
    for message in messages:
        role = "model" if message["role"] == "assistant" else "user"
        blocks = message["content"]
        if isinstance(blocks, str):
            blocks = [{"type": "text", "text": blocks}]
        parts: list[dict[str, Any]] = []
        for block in blocks:
            part: dict[str, Any]
            if block["type"] == "text":
                part = {"text": block["text"]}
            elif block["type"] == "tool_use":
                names[block["id"]] = block["name"]
                call = {"name": block["name"], "args": block["input"]}
                if not block["id"].startswith(_LOCAL_ID):
                    call["id"] = block["id"]
                part = {"functionCall": call}
            else:  # tool_result
                key = "error" if block.get("is_error") else "result"
                answer: dict[str, Any] = {
                    "name": names[block["tool_use_id"]],
                    "response": {key: block["content"]},
                }
                if not block["tool_use_id"].startswith(_LOCAL_ID):
                    answer["id"] = block["tool_use_id"]
                part = {"functionResponse": answer}
            if "thought_signature" in block:
                part["thoughtSignature"] = block["thought_signature"]
            parts.append(part)
        if contents and contents[-1]["role"] == role:
            contents[-1]["parts"] += parts
        else:
            contents.append({"role": role, "parts": parts})
    return contents


class GeminiClient:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self.settings = settings
        self._client = httpx.Client(timeout=settings.llm_timeout_s, transport=transport)

    def _request(
        self,
        tier: Tier,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
    ) -> tuple[str, str, dict[str, str], dict[str, Any]]:
        s = self.settings
        if not s.gemini_api_key:
            raise LLMUnavailable("auth: KAIROS_GEMINI_API_KEY is not set")
        strong = tier == "strong"
        model = s.gemini_strong_model if strong else s.gemini_fast_model
        effort = s.llm_strong_effort if strong else s.llm_fast_effort
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": _to_contents(messages),
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "thinkingConfig": {
                    "thinkingLevel": "high" if effort in ("xhigh", "max") else effort
                },
            },
        }
        if tools:
            body["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": t["name"],
                            "description": t["description"],
                            "parametersJsonSchema": t["input_schema"],
                        }
                        for t in tools
                    ]
                }
            ]
        url = f"{BASE_URL}/models/{model}:generateContent"
        # The key goes in a header so it never lands in a URL that gets logged.
        return model, url, {"x-goog-api-key": s.gemini_api_key}, body

    def _check(self, resp: httpx.Response) -> dict[str, Any] | None:
        """Parsed body on success, ``None`` when the call is worth retrying."""
        if resp.status_code == 429 or resp.status_code >= 500:
            return None
        if resp.status_code in (401, 403) or "API_KEY_INVALID" in resp.text:
            raise LLMUnavailable(f"auth: provider {resp.status_code}")
        if resp.is_error:
            raise LLMBadRequest(f"provider {resp.status_code}: {resp.text[:500]}")
        data: dict[str, Any] = resp.json()
        return data

    def _result(
        self, data: dict[str, Any], model: str, tier: Tier, latency: float
    ) -> LLMResponse:
        meta = data.get("usageMetadata", {})
        cached = meta.get("cachedContentTokenCount", 0)
        usage = Usage(
            input_tokens=max(meta.get("promptTokenCount", 0) - cached, 0),
            # Thinking tokens are billed as output.
            output_tokens=meta.get("candidatesTokenCount", 0) + meta.get("thoughtsTokenCount", 0),
            cache_read_tokens=cached,
        )
        s = self.settings
        cost = _cost(usage, s.gemini_price_strong if tier == "strong" else s.gemini_price_fast)
        _record(model, usage, cost, latency)

        candidate = (data.get("candidates") or [{}])[0]
        finish = candidate.get("finishReason", "")
        if finish in _BROKEN:
            raise LLMUnavailable(f"provider returned {finish}")
        content: list[dict[str, Any]] = []
        calls: list[ToolCall] = []
        text = ""
        for part in candidate.get("content", {}).get("parts", []):
            block: dict[str, Any]
            if "functionCall" in part:
                fc = part["functionCall"]
                call = ToolCall(
                    fc.get("id") or f"{_LOCAL_ID}{uuid.uuid4().hex[:12]}",
                    fc["name"],
                    dict(fc.get("args") or {}),
                )
                calls.append(call)
                block = {"type": "tool_use", "id": call.id, "name": call.name, "input": call.input}
            elif "text" in part and not part.get("thought"):
                text += part["text"]
                block = {"type": "text", "text": part["text"]}
            else:
                continue
            if "thoughtSignature" in part:
                block["thought_signature"] = part["thoughtSignature"]
            content.append(block)

        stop = "tool_use" if calls else "max_tokens" if finish == "MAX_TOKENS" else "end_turn"
        if finish in _REFUSALS or data.get("promptFeedback", {}).get("blockReason"):
            stop, calls = "refusal", []
            text = text or "I can't help with that request."
            content = [{"type": "text", "text": text}]
        elif not content:
            raise LLMUnavailable(f"empty response ({finish or 'no candidates'})")
        return LLMResponse(text, calls, content, stop, model, usage, cost, latency * 1000)

    def complete(
        self,
        *,
        tier: Tier,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int = 16000,
    ) -> LLMResponse:
        model, url, headers, body = self._request(tier, system, messages, tools, max_tokens)
        start = time.perf_counter()
        failure = "no attempt"
        for attempt in range(self.settings.llm_max_retries + 1):
            if attempt:
                time.sleep(min(2 ** (attempt - 1), 8))
            try:
                resp = self._client.post(url, headers=headers, json=body)
            except httpx.HTTPError as exc:
                failure = f"connection/timeout ({type(exc).__name__})"
                continue
            data = self._check(resp)
            if data is not None:
                return self._result(data, model, tier, time.perf_counter() - start)
            failure = f"provider {resp.status_code}"
        raise LLMUnavailable(failure)

    async def acomplete(
        self,
        *,
        tier: Tier,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int = 16000,
    ) -> LLMResponse:
        return await asyncio.to_thread(
            self.complete,
            tier=tier,
            system=system,
            messages=messages,
            tools=tools,
            max_tokens=max_tokens,
        )
