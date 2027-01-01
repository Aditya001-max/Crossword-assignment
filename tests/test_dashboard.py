"""End-to-end tests for the local interactive dashboard server (zero API calls)."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

from dashboard.server import LiveExperimentManager, create_server


def _req(base: str, path: str, method: str = "GET", body: dict | None = None) -> tuple[int, str]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    r = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def test_dashboard_routes_security_and_validation() -> None:
    srv = create_server("127.0.0.1", 0)
    port = srv.server_address[1]
    base = f"http://127.0.0.1:{port}"
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        # 1. Serves HTML frontend & static assets
        code, html = _req(base, "/")
        assert code == 200
        assert "News Crossword Engine" in html
        assert "Crossword AI Studio" in html

        code, css = _req(base, "/styles.css")
        assert code == 200
        assert "--accent" in css

        code, js = _req(base, "/app.js")
        assert code == 200
        assert "initStudio" in js or "loadRun" in js

        code, fav = _req(base, "/favicon.ico")
        assert code == 204
        assert fav == ""

        # 1b. News summary returns headlines/topic counts only (no full article bodies)
        code, raw_news = _req(base, "/api/news-summary/2026-12-17")
        assert code == 200
        news_data = json.loads(raw_news)
        if news_data["available"]:
            assert news_data["total_articles"] > 0
            assert "body_text" not in raw_news
            assert "headlines" in news_data
        code, raw_bad = _req(base, "/api/news-summary/../../.env")
        assert code == 200
        assert json.loads(raw_bad)["available"] is False

        # 2. /api/runs lists real runs and never leaks key values
        code, raw = _req(base, "/api/runs")
        assert code == 200
        meta = json.loads(raw)
        run_ids = {r["run_id"] for r in meta["runs"]}
        assert "official-v2" in run_ids
        assert "AQ." not in raw
        assert "has_llm_key" in meta["config"]

        # 3. /api/run/official-v2 returns real 5 rounds + ablation + states + puzzles
        code, raw_run = _req(base, "/api/run/official-v2")
        assert code == 200
        run_data = json.loads(raw_run)
        assert len(run_data["improvement_log"]) == 5
        assert run_data["ablation"]["mean_loss_v5"] == 1.8333
        assert len(run_data["states"]) == 6
        assert any(p["label"] == "final-1" and p["submission"] is not None for p in run_data["puzzles"])

        # 4. Path traversal blocked
        code, _ = _req(base, "/api/run/../../.env")
        assert code == 404

        # 5. Live validator runs unmodified official check_puzzle.py
        code, raw_val = _req(base, "/api/validate", method="POST", body={"submission_name": "final-1"})
        assert code == 200
        val = json.loads(raw_val)
        assert val["ok"] is True
        assert "PASS" in val["output"]

        # 6. Disallowed validator target rejected
        code, _ = _req(base, "/api/validate", method="POST", body={"submission_name": "../.env"})
        assert code == 400
    finally:
        srv.shutdown()
        srv.server_close()


def test_live_manager_validation_and_guards() -> None:
    mgr = LiveExperimentManager()
    ok, _ = mgr.start("../escape", ["2026-12-30"])
    assert ok is False
    ok, _ = mgr.start("good-id", [])
    assert ok is False
    ok, _ = mgr.start("good-id", ["2026-12-30", "2026-12-30"])
    assert ok is False
    ok, _ = mgr.start("good-id", ["1999-01-01"])
    assert ok is False
    ok, _ = mgr.pause()
    assert ok is False
    assert mgr.status()["status"] == "idle"
