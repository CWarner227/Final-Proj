import json
from functools import cached_property
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

import httpx
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator

from app.errors import ApiError
from app.models.task import TASK_FIELDS, now, utc_iso

PROMPT = (Path(__file__).parents[1] / "prompts" / "task_analysis.txt").read_text(encoding="utf-8").strip()
SENTIMENTS = ("positive", "neutral", "negative", "mixed")
Indicator = Literal["stress", "anxiety", "motivation", "frustration", "confidence", "none_detected"]
Score = Annotated[int, Field(ge=0, le=100)]
Action = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]


class Analysis(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)
    sentiment: Literal["positive", "neutral", "negative", "mixed"]
    emotional_indicators: list[Indicator] = Field(min_length=1, max_length=5)
    urgency: Literal["low", "medium", "high", "critical"]
    stress_score: Score
    importance_score: Score
    explanation: str = Field(min_length=1, max_length=500)
    next_actions: list[Action] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def validate_indicators(self):
        indicators = self.emotional_indicators
        if len(set(indicators)) != len(indicators) or ("none_detected" in indicators and len(indicators) != 1):
            raise ValueError("Provide distinct indicators or none_detected by itself.")
        return self


class AIError(ApiError):
    pass


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


class AIService:
    def __init__(self, *, model, api_key="", mode="real", client=None):
        self.model = model
        self.api_key = api_key
        self.mode = mode
        self._client = client
        self.lock = Lock()

    @cached_property
    def client(self):
        if self._client is not None:
            return self._client
        if not self.api_key:
            raise AIError("ai_not_configured", "Gemini is unavailable. Set GEMINI_API_KEY and restart TaskPulse.", 503)
        return genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(timeout=20000,
                                           retry_options=types.HttpRetryOptions(attempts=1)),
        )

    def analyze(self, task):
        if self.mode == "mock":
            analysis = Analysis(
                sentiment="neutral", emotional_indicators=["none_detected"], urgency="medium",
                stress_score=0, importance_score=50,
                explanation="Mock analysis for offline demonstration.",
                next_actions=["Identify a first action and set aside ten minutes to begin."],
            )
            model = "mock"
        else:
            analysis = self._call_gemini(task)
            model = self.model
        return {**analysis.model_dump(), "model": model, "analyzed_at": utc_iso(now())}

    def _call_gemini(self, task):
        context = {key: task[key] for key in TASK_FIELDS if task.get(key) not in (None, "")}
        contents = json.dumps({"reference_date": now().date().isoformat(), "task": context}, ensure_ascii=False)
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=PROMPT,
                    response_mime_type="application/json",
                    response_json_schema=Analysis.model_json_schema(),
                    max_output_tokens=1536,
                ),
            )
        except (httpx.TimeoutException, TimeoutError):
            raise AIError("ai_timeout", "Gemini took too long to respond. Try again.", 503) from None
        except errors.APIError as error:
            if error.code == 429:
                raise AIError("ai_rate_limited", "Gemini reached its rate limit. Wait before retrying.", 429) from None
            if error.code in {408, 504}:
                raise AIError("ai_timeout", "Gemini took too long to respond. Try again.", 503) from None
            raise AIError("ai_unavailable", "Gemini is unavailable. Check the API key and model, then retry.", 503) from None
        except httpx.RequestError:
            raise AIError("ai_unavailable", "Could not reach Gemini. Try again.", 503) from None
        try:
            data = json.loads(response.text, object_pairs_hook=unique_keys)
            return Analysis.model_validate(data)
        except (ValueError, TypeError, ValidationError):
            raise AIError("ai_invalid_response", "Gemini returned an invalid analysis. Try again.", 503) from None
