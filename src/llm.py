"""Provider-agnostic LLMClient interface with token/cost tracking, retries, and MockLLMClient."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from src.config import Settings, redact_secret
from src.schemas import LLMUsageStats

T = TypeVar("T", bound=BaseModel)

# Rough reference pricing per 1M tokens (USD) — verify against live account billing!
REFERENCE_PRICING_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-haiku": (0.10, 0.50),
    "claude-sonnet": (2.00, 10.00),
    "gemini-2.5-flash": (0.0, 0.0),  # Free tier default; paid tier differs
    "gemini-2.0-flash": (0.0, 0.0),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1-mini": (0.40, 1.60),
    "mock": (0.0, 0.0),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    model_l = model.lower()
    in_rate, out_rate = 0.0, 0.0
    for key, rates in REFERENCE_PRICING_PER_MTOK.items():
        if key in model_l:
            in_rate, out_rate = rates
            break
    return round((input_tokens * in_rate + output_tokens * out_rate) / 1_000_000.0, 6)


class BudgetExceededError(RuntimeError):
    """Raised when cumulative LLM spend reaches MAX_BUDGET_USD."""


class LLMClient(Protocol):
    model_name: str
    usage: LLMUsageStats

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.0,
        purpose: str = "generic",
    ) -> T: ...

    def snapshot_usage(self) -> LLMUsageStats: ...

    def reset_usage(self) -> None: ...


class BaseTrackedLLMClient:
    def __init__(self, model_name: str, max_budget_usd: float = 5.0) -> None:
        self.model_name = model_name
        self.max_budget_usd = max_budget_usd
        self.usage = LLMUsageStats()
        # Optional hook for tests to inspect raw serialized prompts
        self.last_calls: list[dict[str, Any]] = []

    def _record(
        self, input_tokens: int, output_tokens: int, latency_s: float, retries: int = 0
    ) -> None:
        self.usage.calls += 1
        self.usage.input_tokens += input_tokens
        self.usage.output_tokens += output_tokens
        self.usage.est_cost_usd = round(
            self.usage.est_cost_usd + estimate_cost_usd(self.model_name, input_tokens, output_tokens),
            6,
        )
        self.usage.latency_s = round(self.usage.latency_s + latency_s, 4)
        self.usage.retries += retries
        if self.max_budget_usd > 0 and self.usage.est_cost_usd > self.max_budget_usd:
            raise BudgetExceededError(
                f"Estimated spend ${self.usage.est_cost_usd:.4f} exceeded cap ${self.max_budget_usd:.4f}"
            )

    def snapshot_usage(self) -> LLMUsageStats:
        return self.usage.model_copy(deep=True)

    def reset_usage(self) -> None:
        self.usage = LLMUsageStats()


def _extract_json_object(raw: str) -> str:
    """Strip markdown code fences if a provider wraps JSON."""
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    if fence:
        return fence.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


def _validate_with_repair(
    call_fn: Callable[[str], tuple[str, int, int]],
    user_prompt: str,
    response_model: type[T],
    max_repair: int = 2,
) -> tuple[T, int, int, int]:
    total_in = 0
    total_out = 0
    retries = 0
    prompt = user_prompt
    last_err: Exception | None = None
    for attempt in range(max_repair + 1):
        raw, tin, tout = call_fn(prompt)
        total_in += tin
        total_out += tout
        try:
            cleaned = _extract_json_object(raw)
            parsed = response_model.model_validate_json(cleaned)
            return parsed, total_in, total_out, retries
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            last_err = exc
            if attempt < max_repair:
                retries += 1
                prompt = (
                    f"{user_prompt}\n\n"
                    f"PREVIOUS OUTPUT FAILED VALIDATION: {str(exc)[:600]}\n"
                    f"Return ONLY valid JSON matching schema: {json.dumps(response_model.model_json_schema())}"
                )
    raise RuntimeError(f"LLM failed to produce valid {response_model.__name__}: {last_err}")


class AnthropicLLMClient(BaseTrackedLLMClient):
    def __init__(
        self, api_key: str, model_name: str, timeout_s: float = 45.0, max_budget_usd: float = 5.0
    ) -> None:
        super().__init__(model_name, max_budget_usd=max_budget_usd)
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is missing. Set it in .env.")
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key, timeout=timeout_s)

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.0,
        purpose: str = "generic",
    ) -> T:
        schema_str = json.dumps(response_model.model_json_schema())
        sys_full = f"{system_prompt}\n\nReturn ONLY a raw JSON object matching this JSON Schema:\n{schema_str}"
        t0 = time.perf_counter()

        def _invoke(p: str) -> tuple[str, int, int]:
            for backoff in (0.0, 1.5, 4.0):
                if backoff:
                    time.sleep(backoff)
                try:
                    msg = self._client.messages.create(
                        model=self.model_name,
                        max_tokens=4096,
                        temperature=temperature,
                        system=sys_full,
                        messages=[{"role": "user", "content": p}],
                    )
                    text = "".join(
                        b.text for b in msg.content if getattr(b, "type", None) == "text"
                    )
                    return text, msg.usage.input_tokens, msg.usage.output_tokens
                except Exception as exc:  # pragma: no cover - live API retry
                    if "429" in str(exc) or "overloaded" in str(exc).lower() or "timeout" in str(exc).lower():
                        continue
                    raise
            raise RuntimeError("Anthropic API retries exhausted.")

        parsed, tin, tout, retries = _validate_with_repair(_invoke, user_prompt, response_model)
        self._record(tin, tout, time.perf_counter() - t0, retries=retries)
        return parsed


class GeminiRestLLMClient(BaseTrackedLLMClient):
    """Lightweight Gemini REST client using httpx (no extra SDK install required)."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(
        self, api_key: str, model_name: str, timeout_s: float = 45.0, max_budget_usd: float = 5.0
    ) -> None:
        super().__init__(model_name, max_budget_usd=max_budget_usd)
        if not api_key:
            raise ValueError("GEMINI_API_KEY is missing. Set it in .env.")
        self._api_key = api_key
        self._timeout = timeout_s

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.0,
        purpose: str = "generic",
    ) -> T:
        schema_str = json.dumps(response_model.model_json_schema())
        url = f"{self.BASE_URL}/{self.model_name}:generateContent"
        t0 = time.perf_counter()

        def _invoke(p: str) -> tuple[str, int, int]:
            payload = {
                "system_instruction": {"parts": [{"text": f"{system_prompt}\nSchema: {schema_str}"}]},
                "contents": [{"role": "user", "parts": [{"text": p}]}],
                "generationConfig": {
                    "temperature": temperature,
                    "responseMimeType": "application/json",
                    "thinkingConfig": {"thinkingBudget": 0},
                },
            }
            last_block = "transport_error"
            for backoff in (0.0, 4.0, 10.0, 20.0):
                if backoff:
                    time.sleep(backoff)
                try:
                    with httpx.Client(timeout=self._timeout) as client:
                        resp = client.post(
                            url,
                            headers={"x-goog-api-key": self._api_key},
                            json=payload,
                        )
                except httpx.TransportError:
                    continue
                if resp.status_code == 400 and "thinkingConfig" in resp.text:
                    payload["generationConfig"].pop("thinkingConfig", None)
                    continue
                if resp.status_code in (429, 500, 502, 503, 504):
                    retry_after = resp.headers.get("retry-after")
                    if retry_after and retry_after.isdigit():
                        time.sleep(min(float(retry_after), 20.0))
                    continue
                if resp.status_code >= 400:
                    raise RuntimeError(
                        f"Gemini API HTTP {resp.status_code} for model '{self.model_name}': "
                        f"{redact_secret(resp.text[:300], self._api_key)}"
                    )
                data = resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    block_reason = (data.get("promptFeedback") or {}).get("blockReason", "empty_candidates")
                    last_block = block_reason
                    if block_reason in ("OTHER", "empty_candidates"):
                        continue
                    raise RuntimeError(f"Gemini returned no candidates ({block_reason}).")
                content = candidates[0].get("content") or {}
                parts = content.get("parts") or []
                text = "".join(
                    p.get("text", "") for p in parts if not p.get("thought")
                ).strip()
                if not text:
                    last_block = candidates[0].get("finishReason", "empty_text")
                    continue
                um = data.get("usageMetadata", {})
                return (
                    text,
                    int(um.get("promptTokenCount", 0)),
                    int(um.get("candidatesTokenCount", 0)),
                )
            raise RuntimeError(f"Gemini API retries exhausted (last={last_block}).")

        parsed, tin, tout, retries = _validate_with_repair(_invoke, user_prompt, response_model)
        self._record(tin, tout, time.perf_counter() - t0, retries=retries)
        return parsed


class OpenAIRestLLMClient(BaseTrackedLLMClient):
    """Lightweight OpenAI Chat Completions REST client using httpx (no extra SDK install)."""

    URL = "https://api.openai.com/v1/chat/completions"

    def __init__(
        self, api_key: str, model_name: str, timeout_s: float = 45.0, max_budget_usd: float = 5.0
    ) -> None:
        super().__init__(model_name, max_budget_usd=max_budget_usd)
        if not api_key:
            raise ValueError("OPENAI_API_KEY is missing. Set it in .env.")
        self._api_key = api_key
        self._timeout = timeout_s

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.0,
        purpose: str = "generic",
    ) -> T:
        schema_str = json.dumps(response_model.model_json_schema())
        t0 = time.perf_counter()

        def _invoke(p: str) -> tuple[str, int, int]:
            headers = {"Authorization": f"Bearer {self._api_key}"}
            payload = {
                "model": self.model_name,
                "temperature": temperature,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": f"{system_prompt}\nReturn JSON matching schema: {schema_str}"},
                    {"role": "user", "content": p},
                ],
            }
            for backoff in (0.0, 1.5, 4.0):
                if backoff:
                    time.sleep(backoff)
                try:
                    with httpx.Client(timeout=self._timeout) as client:
                        resp = client.post(self.URL, headers=headers, json=payload)
                except httpx.TransportError:
                    continue
                if resp.status_code in (429, 500, 502, 503, 504):
                    continue
                if resp.status_code >= 400:
                    raise RuntimeError(
                        f"OpenAI API HTTP {resp.status_code} for model '{self.model_name}': "
                        f"{redact_secret(resp.text[:300], self._api_key)}"
                    )
                data = resp.json()
                text = data["choices"][0]["message"]["content"]
                u = data.get("usage", {})
                return text, int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0))
            raise RuntimeError("OpenAI API retries exhausted.")

        parsed, tin, tout, retries = _validate_with_repair(_invoke, user_prompt, response_model)
        self._record(tin, tout, time.perf_counter() - t0, retries=retries)
        return parsed


class MockLLMClient(BaseTrackedLLMClient):
    """Deterministic offline mock client for unit/integration tests and dry runs.

    NEVER disguise mock outputs as live experimental submission results.
    """

    def __init__(
        self,
        handler: Callable[[str, str, str, type[BaseModel]], dict[str, Any]],
        record_calls: bool = True,
    ) -> None:
        super().__init__(model_name="mock-offline-v1", max_budget_usd=0.0)
        self._handler = handler
        self._record_calls = record_calls

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.0,
        purpose: str = "generic",
    ) -> T:
        t0 = time.perf_counter()
        if self._record_calls:
            self.last_calls.append(
                {
                    "purpose": purpose,
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "response_model": response_model.__name__,
                    "temperature": temperature,
                }
            )
        payload = self._handler(purpose, system_prompt, user_prompt, response_model)
        parsed = response_model.model_validate(payload)
        self._record(len(user_prompt) // 4, len(json.dumps(payload)) // 4, time.perf_counter() - t0)
        return parsed


def build_llm_client(settings: Settings, mock_handler: Callable[..., dict[str, Any]] | None = None) -> BaseTrackedLLMClient:
    if settings.llm_provider == "mock":
        if mock_handler is None:
            raise ValueError("MockLLMClient requires a mock_handler.")
        return MockLLMClient(mock_handler)
    key = settings.require_llm_key()
    if settings.llm_provider == "anthropic":
        return AnthropicLLMClient(key, settings.llm_model, settings.request_timeout_s, settings.max_budget_usd)
    if settings.llm_provider == "gemini":
        return GeminiRestLLMClient(key, settings.llm_model, settings.request_timeout_s, settings.max_budget_usd)
    if settings.llm_provider == "openai":
        return OpenAIRestLLMClient(key, settings.llm_model, settings.request_timeout_s, settings.max_budget_usd)
    raise ValueError(f"Unsupported LLM provider: {settings.llm_provider}")
