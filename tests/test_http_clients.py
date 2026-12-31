"""Offline HTTP-mocked tests for GuardianNewsClient, live LLM REST/SDK adapters, and CLI guards."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from pydantic import BaseModel

import main as cli_main
from src.config import ASSIGNMENT_DIR
from src.llm import (
    AnthropicLLMClient,
    BudgetExceededError,
    GeminiRestLLMClient,
    OpenAIRestLLMClient,
)
from src.news import GuardianNewsClient


class _Ping(BaseModel):
    answer: str


def _make_guardian_item(url: str, title: str, pub_date: str, section: str, body: str) -> dict:
    return {
        "webUrl": url,
        "webTitle": title,
        "webPublicationDate": pub_date,
        "sectionId": section,
        "fields": {"headline": title, "bodyText": body},
    }


def test_guardian_fetch_filters_dates_dedups_skips_thin_and_caches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = {"count": 0}
    long_body = "This verified report contains well over eighty characters of clean readable news prose for testing."

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        # Simulate transient 429 on very first request
        if calls["count"] == 1:
            return httpx.Response(429, json={"error": "rate limit"})
        sec = request.url.params.get("section", "")
        if "sport" in sec:
            results = [
                _make_guardian_item("https://theguardian.com/s1", "Derby Thriller", "2026-12-30T10:00:00Z", "football", f"<p>{long_body}</p>"),
                _make_guardian_item("https://theguardian.com/s1", "Derby Thriller", "2026-12-30T10:00:00Z", "football", long_body),  # dup URL
                _make_guardian_item("https://theguardian.com/old", "Yesterday Story", "2026-12-29T23:55:00Z", "sport", long_body),  # wrong UTC date!
                _make_guardian_item("https://theguardian.com/thin", "Tiny stub", "2026-12-30T12:00:00Z", "sport", "Too short."),  # thin body
            ]
        elif "film" in sec:
            results = [_make_guardian_item("https://theguardian.com/e1", "Film Hits Record", "2026-12-30T11:00:00Z", "film", long_body)]
        elif "politics" in sec:
            results = [_make_guardian_item("https://theguardian.com/c1", "Budget Vote", "2026-12-30T09:00:00Z", "politics", long_body)]
        else:
            results = [_make_guardian_item("https://theguardian.com/o1", "Solar Milestone", "2026-12-30T08:00:00Z", "science", long_body)]
        return httpx.Response(200, json={"response": {"results": results}})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def _patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", _patched_client)
    monkeypatch.setattr("time.sleep", lambda _s: None)

    gc = GuardianNewsClient(api_key="super-secret-guardian-key", min_interval_s=0.0, cache_dir=tmp_path)
    corpus = gc.fetch_day("2026-12-30", per_topic=4)
    assert len(corpus.articles) == 4
    assert all(a.published_date == "2026-12-30" for a in corpus.articles)
    assert all("<p>" not in a.body_text for a in corpus.articles)
    assert {a.topic for a in corpus.articles} == {"sports", "entertainment", "current_affairs", "other"}
    assert (tmp_path / "2026-12-30.json").exists()

    # Second call MUST hit disk cache without new HTTP requests
    before_calls = calls["count"]
    cached = gc.fetch_day("2026-12-30", per_topic=4)
    assert calls["count"] == before_calls
    assert len(cached.articles) == 4


def test_guardian_sends_key_in_header_and_redacts_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen_headers: list[str] = []
    seen_query_keys: list[bool] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("api-key", ""))
        seen_query_keys.append("api-key" in request.url.params)
        return httpx.Response(401, text="Unauthorized key=my-secret-gkey")

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda *a, **kw: real_client(*a, transport=transport, **kw))
    gc = GuardianNewsClient(api_key="my-secret-gkey", min_interval_s=0.0, cache_dir=tmp_path)
    with pytest.raises(RuntimeError) as exc_info:
        gc.fetch_day("2026-12-30")
    assert seen_headers == ["my-secret-gkey"]
    assert seen_query_keys == [False]
    assert "my-secret-gkey" not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


def test_guardian_missing_persona_topic_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    long_body = "Only sports news was returned on this simulated failure test date with enough prose characters."

    def handler(request: httpx.Request) -> httpx.Response:
        sec = request.url.params.get("section", "")
        if "sport" in sec:
            results = [_make_guardian_item("https://theguardian.com/s1", "Match", "2026-12-30T10:00:00Z", "sport", long_body)]
        else:
            results = []
        return httpx.Response(200, json={"response": {"results": results}})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda *a, **kw: real_client(*a, transport=transport, **kw))
    gc = GuardianNewsClient(api_key="test-key", min_interval_s=0.0, cache_dir=tmp_path)
    with pytest.raises(RuntimeError, match="missing required persona topics"):
        gc.fetch_day("2026-12-30")


def test_gemini_rest_repair_retry_and_429(monkeypatch: pytest.MonkeyPatch) -> None:
    seq = [
        httpx.Response(429, json={"error": "quota"}),
        httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "not valid json"}]}}], "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 10}}),
        httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '```json\n{"answer": "OKAY"}\n```'}]}}], "usageMetadata": {"promptTokenCount": 70, "candidatesTokenCount": 12}}),
    ]
    idx = {"i": 0}

    def handler(_req: httpx.Request) -> httpx.Response:
        r = seq[idx["i"]]
        idx["i"] += 1
        return r

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda *a, **kw: real_client(*a, transport=transport, **kw))
    monkeypatch.setattr("time.sleep", lambda _s: None)

    client = GeminiRestLLMClient(api_key="fake", model_name="gemini-2.5-flash")
    res = client.generate_json(system_prompt="sys", user_prompt="usr", response_model=_Ping)
    assert res.answer == "OKAY"
    assert client.usage.calls == 1
    assert client.usage.retries == 1
    assert client.usage.input_tokens == 120
    assert client.usage.output_tokens == 22


def test_openai_rest_and_budget_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps({"answer": "YES"})}}],
                "usage": {"prompt_tokens": 500_000, "completion_tokens": 500_000},
            },
        )

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda *a, **kw: real_client(*a, transport=transport, **kw))

    client = OpenAIRestLLMClient(api_key="fake", model_name="gpt-4o-mini", max_budget_usd=0.10)
    with pytest.raises(BudgetExceededError):
        client.generate_json(system_prompt="sys", user_prompt="usr", response_model=_Ping)


def test_anthropic_client_parses_sdk_response(monkeypatch: pytest.MonkeyPatch) -> None:
    client = AnthropicLLMClient.__new__(AnthropicLLMClient)
    client.model_name = "claude-haiku-test"
    client.max_budget_usd = 5.0
    from src.schemas import LLMUsageStats

    client.usage = LLMUsageStats()
    client.last_calls = []

    fake_msg = SimpleNamespace(
        content=[SimpleNamespace(type="text", text='{"answer": "CLAUDE"}')],
        usage=SimpleNamespace(input_tokens=100, output_tokens=20),
    )
    client._client = SimpleNamespace(
        messages=SimpleNamespace(create=lambda **_kw: fake_msg)
    )
    res = client.generate_json(system_prompt="sys", user_prompt="usr", response_model=_Ping)
    assert res.answer == "CLAUDE"
    assert client.usage.input_tokens == 100
    assert client.usage.output_tokens == 20


def test_cli_guards_and_validate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    assert cli_main.main(["train", "--rounds", "5", "--dates", "a", "b", "c", "d", "e"]) == 2
    assert cli_main.main(["evaluate", "--run-id", "x", "--train-dates", "a", "--final-dates", "b", "c", "d"]) == 2
    assert cli_main.main(["validate", str(ASSIGNMENT_DIR / "sample_puzzle.json")]) == 0
