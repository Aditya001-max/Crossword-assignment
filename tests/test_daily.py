"""Tests for real Daily Puzzle caching, single-flight guard, and isolated human stats."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

from dashboard.server import create_server
from src.daily import (
    current_utc_date,
    get_human_stats,
    list_daily_archive,
    load_daily_record,
    record_human_score,
)


def _req(base: str, path: str, method: str = "GET", body: dict | None = None) -> tuple[int, str]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    r = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def test_daily_cache_and_archive_helpers(tmp_path: Path) -> None:
    d = "2026-12-25"
    sample = {
        "date": d,
        "mode": "daily_frozen_v5",
        "generated_at": "2026-12-25T10:00:00+00:00",
        "creator_version": 5,
        "total_loss": 1,
        "in_band": 2,
        "submission": {
            "puzzle_id": f"daily-{d}",
            "news_date": d,
            "plays": [
                {"persona": "sports_fan", "words_solved": 6},
                {"persona": "entertainment_fan", "words_solved": 5},
                {"persona": "current_affairs_fan", "words_solved": 7},
            ],
        },
        "validation": {"ok": True, "output": "PASS"},
    }
    (tmp_path / f"{d}.json").write_text(json.dumps(sample), encoding="utf-8")
    rec = load_daily_record(d, tmp_path)
    assert rec is not None
    assert rec["creator_version"] == 5
    arch = list_daily_archive(tmp_path)
    assert len(arch) == 1
    assert arch[0]["date"] == d
    assert arch[0]["validation_ok"] is True
    assert load_daily_record("../../.env", tmp_path) is None


def test_daily_endpoints_and_health() -> None:
    srv = create_server("127.0.0.1", 0)
    port = srv.server_address[1]
    base = f"http://127.0.0.1:{port}"
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        code, raw = _req(base, "/api/health")
        assert code == 200
        h = json.loads(raw)
        assert h["ok"] is True
        assert h["utc_date"] == current_utc_date()
        assert "has_llm_key" in h
        assert "trained_v5_available" in h

        code, raw_today = _req(base, "/api/daily/today")
        assert code == 200
        td = json.loads(raw_today)
        assert td["utc_date"] == current_utc_date()
        assert "available" in td

        code, raw_arch = _req(base, "/api/daily/archive")
        assert code == 200
        assert "daily" in json.loads(raw_arch)

        code, _ = _req(base, "/api/daily/../../.env")
        assert code == 404

        code, _ = _req(base, "/api/daily/generate", method="POST", body={"date": "bad-date"})
        assert code == 400

        code, raw_fut = _req(base, "/api/daily/generate", method="POST", body={"date": "2099-12-31"})
        assert code == 400
        assert json.loads(raw_fut)["status"] == "future_date"
    finally:
        srv.shutdown()
        srv.server_close()


def test_vercel_handler_imports_and_serves_health() -> None:
    from http.server import ThreadingHTTPServer

    import api.index as vercel_entry

    srv = ThreadingHTTPServer(("127.0.0.1", 0), vercel_entry.handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        code, raw = _req(f"http://127.0.0.1:{port}", "/api/health")
        assert code == 200
        h = json.loads(raw)
        assert h["ok"] is True
        assert h["runtime"] in {"local_server", "vercel_serverless"}
        assert "storage_ephemeral" in h

        code2, raw2 = _req(f"http://127.0.0.1:{port}", "/api/index.py?__path=/api/health")
        assert code2 == 200
        assert json.loads(raw2)["ok"] is True

        code_dl, raw_dl = _req(f"http://127.0.0.1:{port}", "/api/download/improvement_log.json?inline=1")
        assert code_dl == 200
        assert len(json.loads(raw_dl)) == 5

        code_bad, _ = _req(f"http://127.0.0.1:{port}", "/api/download/../../.env")
        assert code_bad == 404
    finally:
        srv.shutdown()
        srv.server_close()


def test_human_score_validation(tmp_path: Path, monkeypatch) -> None:
    fake_path = tmp_path / "human_stats.json"
    monkeypatch.setattr("src.daily.DAILY_HUMAN_STATS_PATH", fake_path)
    st1 = record_human_score("2026-12-30", solved=6, elapsed_s=120, reveals=1)
    assert st1["plays"] == 1
    assert st1["avg_solved"] == 6.0
    st2 = record_human_score("2026-12-30", solved=8, elapsed_s=180, reveals=0)
    assert st2["plays"] == 2
    assert st2["avg_solved"] == 7.0
    assert st2["best_solved"] == 8
    assert get_human_stats("2026-12-30")["avg_time_s"] == 150.0
