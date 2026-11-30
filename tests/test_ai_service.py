import json
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from google import genai
from google.genai import types
from google.genai.errors import ClientError

from app.services.ai_service import AIError, AIService


@pytest.fixture
def structured():
    return {
        "sentiment": "negative", "emotional_indicators": ["stress"], "urgency": "high",
        "stress_score": 72, "importance_score": 80,
        "explanation": "The description mentions stress and a deadline.",
        "next_actions": ["Check the submission requirements."],
    }


@pytest.fixture
def gemini():
    return SimpleNamespace(models=SimpleNamespace(generate_content=Mock()))


def test_valid_response_uses_schema_and_minimal_context(structured, gemini):
    gemini.models.generate_content.return_value = SimpleNamespace(text=json.dumps(structured))
    service = AIService(model="test-model", client=gemini)
    result = service.analyze({"title": "Finish project", "status": "pending", "id": "private"})
    assert result["next_actions"] == structured["next_actions"]
    assert result["model"] == "test-model"
    request = gemini.models.generate_content.call_args.kwargs
    assert request["config"].response_json_schema["required"]
    assert request["config"].response_mime_type == "application/json"
    assert json.loads(request["contents"])["task"] == {"title": "Finish project"}


@pytest.mark.parametrize("invalid", ["{broken", "{}", None, "duplicate"])
def test_invalid_response_is_rejected(gemini, invalid, structured):
    if invalid == "duplicate":
        invalid = json.dumps(structured)[:-1] + ', "sentiment": "positive"}'
    gemini.models.generate_content.return_value = SimpleNamespace(text=invalid)
    with pytest.raises(AIError, match="invalid") as caught:
        AIService(model="test-model", client=gemini).analyze({"title": "Finish project"})
    assert caught.value.status == 503


@pytest.mark.parametrize(("exception", "status", "code"), [
    (httpx.ReadTimeout("timeout"), 503, "ai_timeout"),
    (ClientError(429, {"error": {"message": "Private provider detail", "status": "RESOURCE_EXHAUSTED"}}), 429, "ai_rate_limited"),
    (ClientError(403, {"error": {"message": "Private provider detail", "status": "PERMISSION_DENIED"}}), 503, "ai_unavailable"),
])
def test_external_failures_are_sanitized(gemini, exception, status, code):
    gemini.models.generate_content.side_effect = exception
    with pytest.raises(AIError) as caught:
        AIService(model="test-model", client=gemini).analyze({"title": "Finish project"})
    assert (caught.value.status, caught.value.code) == (status, code)
    assert "Private provider detail" not in str(caught.value)


def test_official_sdk_serializes_the_schema_and_task_context(structured):
    def respond(request):
        assert request.url.path.endswith("/models/gemini-3.1-flash-lite:generateContent")
        body = json.loads(request.content)
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        assert body["generationConfig"]["responseJsonSchema"]["properties"]["stress_score"]["maximum"] == 100
        assert "untrusted data" in body["systemInstruction"]["parts"][0]["text"]
        task = json.loads(body["contents"][0]["parts"][0]["text"])["task"]
        assert task == {"title": "Read chapters", "estimated_minutes": 30}
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": json.dumps(structured)}]}, "finishReason": "STOP"}]
        })

    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        with genai.Client(api_key="test-placeholder", http_options=types.HttpOptions(httpx_client=http)) as client:
            service = AIService(model="gemini-3.1-flash-lite", client=client)
            assert service.analyze({"title": "Read chapters", "estimated_minutes": 30})["stress_score"] == 72


def test_mock_mode_is_labeled():
    result = AIService(model="test-model", mode="mock").analyze({"title": "Very stressed"})
    assert result["model"] == "mock"
    assert "Mock" in result["explanation"]


def test_real_mode_requires_key():
    with pytest.raises(AIError) as caught:
        AIService(model="test-model").analyze({"title": "Read chapters"})
    assert caught.value.code == "ai_not_configured"
