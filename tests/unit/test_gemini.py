import json

import httpx
import pytest

from kairos.config import Settings
from kairos.llm.client import LLMBadRequest, LLMUnavailable, build_client
from kairos.llm.gemini import GeminiClient

TOOLS = [{"name": "get_forecast", "description": "f", "input_schema": {"type": "object"}}]
QUESTION = [{"role": "user", "content": "forecast?"}]


def _client(handler, **overrides):
    settings = Settings(
        _env_file=None, llm_provider="gemini", gemini_api_key="k", llm_max_retries=0, **overrides
    )
    return GeminiClient(settings, transport=httpx.MockTransport(handler))


def _reply(parts, finish="STOP"):
    return httpx.Response(
        200,
        json={
            "candidates": [{"content": {"parts": parts}, "finishReason": finish}],
            "usageMetadata": {
                "promptTokenCount": 100,
                "candidatesTokenCount": 10,
                "thoughtsTokenCount": 5,
            },
        },
    )


def _ask(client, messages=QUESTION, tier="strong"):
    return client.complete(tier=tier, system="s", messages=messages, tools=TOOLS)


def test_tool_loop_round_trip_keeps_thought_signature():
    sent = []

    def handler(request):
        sent.append(json.loads(request.content))
        assert request.headers["x-goog-api-key"] == "k"
        assert "key=" not in str(request.url)
        if len(sent) == 1:
            call = {"name": "get_forecast", "args": {"sku_id": "SKU001"}}
            return _reply([{"functionCall": call, "thoughtSignature": "sig"}])
        return _reply([{"text": "12 units"}])

    client = _client(handler)
    first = _ask(client)
    assert first.stop_reason == "tool_use"
    assert first.tool_calls[0].input == {"sku_id": "SKU001"}
    assert first.usage.output_tokens == 15
    assert first.cost_usd > 0

    result = {"type": "tool_result", "tool_use_id": first.tool_calls[0].id, "content": "{}"}
    final = _ask(
        client,
        [
            *QUESTION,
            {"role": "assistant", "content": first.assistant_content},
            {"role": "user", "content": [result]},
        ],
    )
    assert final.text == "12 units"
    model_turn, result_turn = sent[1]["contents"][1:]
    assert model_turn["role"] == "model"
    assert model_turn["parts"][0]["thoughtSignature"] == "sig"
    assert "id" not in model_turn["parts"][0]["functionCall"]
    assert result_turn["parts"][0]["functionResponse"]["name"] == "get_forecast"


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (429, "slow down", LLMUnavailable),
        (503, "down", LLMUnavailable),
        (400, "API_KEY_INVALID", LLMUnavailable),
        (400, "bad schema", LLMBadRequest),
    ],
)
def test_errors_map_to_the_graph_contract(status, body, error):
    with pytest.raises(error):
        _ask(_client(lambda request: httpx.Response(status, text=body)))


def test_safety_block_is_a_refusal():
    response = _ask(_client(lambda request: _reply([], finish="SAFETY")))
    assert response.stop_reason == "refusal"
    assert response.tool_calls == []
    assert response.text


def test_missing_key_degrades_instead_of_crashing():
    settings = Settings(_env_file=None, llm_provider="gemini", gemini_api_key=None)
    with pytest.raises(LLMUnavailable):
        _ask(GeminiClient(settings))


def test_factory_wraps_gemini_in_the_breaker():
    settings = Settings(_env_file=None, llm_provider="gemini", gemini_api_key="k")
    assert type(build_client(settings)).__name__ == "ResilientLLM"
