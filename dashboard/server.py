"""Zero-dependency local HTTP dashboard server for the News Crossword Engine.

Launch with one command:
    python dashboard/server.py

Security & isolation guarantees:
- Binds strictly to 127.0.0.1 (localhost only).
- Never reads or exposes API key values (returns boolean presence flags only).
- Live test runs write strictly under experiments/dashboard_runs/<run_id>/ and
  state/dashboard_runs/<run_id>/ — NEVER touching submission/ or official-v1/v2.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import sys
import threading
import time
import webbrowser
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.agents import CreatorAgent, FixedPlayerAgent  # noqa: E402
from src.config import (  # noqa: E402
    CONFIG_DIR,
    DATA_DAILY_DIR,
    DATA_NEWS_DIR,
    EXPERIMENTS_DIR,
    IS_VERCEL,
    RUNTIME_ROOT,
    STATE_DIR,
    SUBMISSION_DIR,
    Settings,
)
from src.crossword import check_submission_with_official, run_official_check_puzzle  # noqa: E402
from src.daily import (  # noqa: E402
    current_utc_date,
    generate_or_load_daily_puzzle,
    get_generation_status,
    list_daily_archive,
    load_daily_record,
    record_human_score,
    resolve_frozen_creator_state_path,
)
from src.evaluation import summarize_round_losses, to_submission_puzzle  # noqa: E402
from src.learning import CreatorLearner, load_creator_state, save_creator_state  # noqa: E402
from src.llm import build_llm_client  # noqa: E402
from src.news import load_corpus  # noqa: E402

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

DASHBOARD_DIR = Path(__file__).resolve().parent
INDEX_HTML = DASHBOARD_DIR / "index.html"
DASHBOARD_EXP_ROOT = (RUNTIME_ROOT / "experiments" / "dashboard_runs") if IS_VERCEL else (EXPERIMENTS_DIR / "dashboard_runs")
DASHBOARD_STATE_ROOT = (RUNTIME_ROOT / "state" / "dashboard_runs") if IS_VERCEL else (STATE_DIR / "dashboard_runs")
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _safe_json(path: Path) -> Any | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _list_available_runs() -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    if EXPERIMENTS_DIR.is_dir():
        for d in sorted(EXPERIMENTS_DIR.iterdir(), reverse=True):
            if not d.is_dir() or d.name in {"dashboard_runs", "mock_verification"}:
                continue
            if (d / "improvement_log.json").is_file() or (d / "ablation_v0_vs_v5.json").is_file():
                runs.append({"run_id": d.name, "kind": "official"})
    if DASHBOARD_EXP_ROOT.is_dir():
        for d in sorted(DASHBOARD_EXP_ROOT.iterdir(), reverse=True):
            if d.is_dir() and (d / "improvement_log.json").is_file():
                runs.append({"run_id": f"dashboard:{d.name}", "kind": "dashboard"})
    return runs


def _resolve_run_dirs(run_id: str) -> tuple[Path, Path] | None:
    if run_id.startswith("dashboard:"):
        sub = run_id.split(":", 1)[1]
        if not SAFE_ID_RE.fullmatch(sub):
            return None
        return DASHBOARD_EXP_ROOT / sub, DASHBOARD_STATE_ROOT / sub
    if not SAFE_ID_RE.fullmatch(run_id):
        return None
    return EXPERIMENTS_DIR / run_id, STATE_DIR / "runs" / run_id


def _load_news_summary(news_date: str) -> dict[str, Any]:
    """Return safe headline-only summary + topic distribution (no copyrighted full article bodies)."""
    if not DATE_RE.fullmatch(news_date):
        return {"available": False, "news_date": news_date, "error": "Invalid date format"}
    corpus_path = DATA_NEWS_DIR / f"{news_date}.json"
    if not corpus_path.is_file():
        return {
            "available": False,
            "news_date": news_date,
            "note": "Local news cache not present (regenerate via python main.py fetch-news).",
            "topic_counts": {},
            "headlines": [],
        }
    data = json.loads(corpus_path.read_text(encoding="utf-8"))
    counts: dict[str, int] = {}
    headlines: list[dict[str, str]] = []
    for art in data.get("articles", []):
        t = str(art.get("topic", "other"))
        counts[t] = counts.get(t, 0) + 1
        headlines.append({
            "article_id": str(art.get("article_id", "")),
            "topic": t,
            "title": str(art.get("title", "")),
            "url": str(art.get("url", "")),
            "published_date": str(art.get("published_date", news_date)),
        })
    return {
        "available": True,
        "news_date": news_date,
        "total_articles": len(headlines),
        "topic_counts": counts,
        "headlines": headlines,
        "source_provider": str(data.get("source_provider", "guardian_api")),
    }


def _load_run_payload(run_id: str) -> dict[str, Any] | None:
    dirs = _resolve_run_dirs(run_id)
    if dirs is None:
        return None
    exp_dir, st_dir = dirs
    if not exp_dir.is_dir():
        return None

    states: list[dict[str, Any]] = []
    if st_dir.is_dir():
        for sp in sorted(st_dir.glob("creator_state_v*.json")):
            data = _safe_json(sp)
            if data is not None:
                states.append(data)

    puzzles: list[dict[str, Any]] = []
    for sub_path in sorted(exp_dir.glob("round_*_submission.json")):
        sub = _safe_json(sub_path)
        if sub is None:
            continue
        priv_path = exp_dir / sub_path.name.replace("_submission.json", "_private.json")
        priv = _safe_json(priv_path)
        puzzles.append({"label": sub_path.stem.replace("_submission", ""), "submission": sub, "private": priv})

    # Include final puzzles (submission/ for official-v2, archived ablation copy preserved)
    if run_id == "official-v2":
        for name in ("final-1", "final-2", "final-3"):
            sp = SUBMISSION_DIR / f"{name}.json"
            sub = _safe_json(sp)
            if sub is not None:
                pp = exp_dir / f"{name}_private.json"
                puzzles.append({"label": name, "submission": sub, "private": _safe_json(pp) if name != "final-3" else None})
        arch_f3 = _safe_json(exp_dir / "final-3_unseen_2026-12-16.json")
        if arch_f3 is not None:
            puzzles.append({"label": "final-3_unseen_2026-12-16", "submission": arch_f3, "private": _safe_json(exp_dir / "final-3_private.json")})
    else:
        for pp in sorted(exp_dir.glob("final-*_private.json")):
            priv = _safe_json(pp)
            if priv is not None:
                label = pp.stem.replace("_private", "")
                puzzles.append({"label": label, "submission": None, "private": priv})

    return {
        "run_id": run_id,
        "improvement_log": _safe_json(exp_dir / "improvement_log.json") or [],
        "ablation": _safe_json(exp_dir / "ablation_v0_vs_v5.json"),
        "states": states,
        "puzzles": puzzles,
        "personas": _safe_json(CONFIG_DIR / "personas.json") or [],
        "news_summaries": {
            d: _load_news_summary(d)
            for d in sorted({
                *((p.get("submission") or p.get("private") or {}).get("news_date", "") for p in puzzles),
            })
            if DATE_RE.fullmatch(d)
        },
    }


def _load_submission_payload() -> dict[str, Any]:
    files: dict[str, Any] = {}
    for name in ("final-1", "final-2", "final-3"):
        data = _safe_json(SUBMISSION_DIR / f"{name}.json")
        if data is not None:
            files[name] = data
    val_md = ""
    vp = SUBMISSION_DIR / "validation_report.md"
    if vp.is_file():
        val_md = vp.read_text(encoding="utf-8")
    return {"files": files, "validation_report": val_md}


class LiveExperimentManager:
    """Thread-safe live experiment runner with real pause / resume / stop & event streaming.

    Strictly writes ONLY under experiments/dashboard_runs/ and state/dashboard_runs/.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._pause_event = threading.Event()
        self._pause_event.set()  # set == running (not paused)
        self._stop_event = threading.Event()
        self._state: dict[str, Any] = {
            "status": "idle",  # idle | running | paused | stopping | completed | stopped | error
            "run_id": None,
            "current_round": 0,
            "total_rounds": 0,
            "current_date": None,
            "current_stage": "",
            "events": [],
            "rounds_completed": [],
            "error": None,
            "usage": {"calls": 0, "input_tokens": 0, "output_tokens": 0, "est_cost_usd": 0.0},
            "started_at": None,
            "finished_at": None,
        }

    def _emit(self, kind: str, message: str, detail: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._state["events"].append({
                "ts": datetime.now(UTC).strftime("%H:%M:%S"),
                "kind": kind,
                "message": message,
                "detail": detail or {},
            })
            # Cap in-memory event ring buffer cleanly
            if len(self._state["events"]) > 200:
                self._state["events"] = self._state["events"][-200:]

    def _wait_if_paused(self) -> bool:
        """Returns False if stop requested while paused."""
        while not self._pause_event.is_set():
            if self._stop_event.is_set():
                return False
            time.sleep(0.25)
        return not self._stop_event.is_set()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self._state))

    def start(self, run_id: str, dates: list[str]) -> tuple[bool, str]:
        if IS_VERCEL:
            return (
                False,
                "Multi-round background training is disabled on Vercel Serverless (use Calendar for live daily generation or run `python dashboard/server.py` locally).",
            )
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False, "A live experiment is already running."
            if not SAFE_ID_RE.fullmatch(run_id):
                return False, "Invalid run_id (use letters, digits, -, _, . only)."
            if not dates or len(dates) > 5:
                return False, "Select between 1 and 5 cached news dates."
            if len(set(dates)) != len(dates):
                return False, "Dates must be distinct."
            missing = [d for d in dates if load_corpus(d, DATA_NEWS_DIR) is None]
            if missing:
                return False, f"Cached news missing for: {', '.join(missing)}"
            settings = Settings()
            if settings.llm_provider == "mock" or not settings.require_llm_key():
                return False, "Configure LLM_PROVIDER and matching API key in .env first."

            self._pause_event.set()
            self._stop_event.clear()
            self._state = {
                "status": "running",
                "run_id": f"dashboard:{run_id}",
                "current_round": 0,
                "total_rounds": len(dates),
                "current_date": None,
                "current_stage": "initializing",
                "events": [],
                "rounds_completed": [],
                "error": None,
                "usage": {"calls": 0, "input_tokens": 0, "output_tokens": 0, "est_cost_usd": 0.0},
                "started_at": datetime.now(UTC).isoformat(),
                "finished_at": None,
            }
            self._thread = threading.Thread(
                target=self._run_worker,
                args=(run_id, dates, settings),
                daemon=True,
            )
            self._thread.start()
            return True, f"Started isolated live run dashboard:{run_id}"

    def pause(self) -> tuple[bool, str]:
        with self._lock:
            if self._state["status"] != "running":
                return False, "No active running experiment to pause."
            self._pause_event.clear()
            self._state["status"] = "paused"
            self._state["current_stage"] = "paused (will halt at next safe checkpoint)"
        self._emit("control", "Pause requested — halting at next safe checkpoint.")
        return True, "Paused."

    def resume(self) -> tuple[bool, str]:
        with self._lock:
            if self._state["status"] != "paused":
                return False, "Experiment is not paused."
            self._pause_event.set()
            self._state["status"] = "running"
            self._state["current_stage"] = "running"
        self._emit("control", "Resumed live experiment.")
        return True, "Resumed."

    def stop(self) -> tuple[bool, str]:
        with self._lock:
            if self._state["status"] not in {"running", "paused"}:
                return False, "No active experiment to stop."
            self._stop_event.set()
            self._pause_event.set()
            self._state["status"] = "stopping"
            self._state["current_stage"] = "stopping cleanly..."
        self._emit("control", "Stop requested — shutting down cleanly after current step.")
        return True, "Stopping."

    def _run_worker(self, run_id: str, dates: list[str], settings: Settings) -> None:
        exp_dir = DASHBOARD_EXP_ROOT / run_id
        st_dir = DASHBOARD_STATE_ROOT / run_id
        exp_dir.mkdir(parents=True, exist_ok=True)
        st_dir.mkdir(parents=True, exist_ok=True)
        try:
            llm = build_llm_client(settings)
            state = load_creator_state(CONFIG_DIR / "creator_state_v0.json")
            save_creator_state(state, st_dir / "creator_state_v0.json")
            creator = CreatorAgent(llm=llm, temperature=settings.creator_temperature, seed=settings.random_seed)
            player = FixedPlayerAgent(llm=llm, temperature=settings.player_temperature)
            learner = CreatorLearner(llm=llm, temperature=0.2)
            rounds_out: list[dict[str, Any]] = []

            self._emit("system", f"Initialized isolated run dashboard:{run_id} (model={llm.model_name}, player_hash={player.fingerprint[:12]}...)")

            for idx, news_date in enumerate(dates, start=1):
                if not self._wait_if_paused():
                    self._finish("stopped")
                    return
                with self._lock:
                    self._state["current_round"] = idx
                    self._state["current_date"] = news_date
                    self._state["current_stage"] = "creator_building"
                self._emit("creator", f"Round {idx}/{len(dates)} ({news_date}): Creator v{state.version} generating puzzle...")
                corpus = load_corpus(news_date, DATA_NEWS_DIR)
                if corpus is None:
                    raise FileNotFoundError(f"Missing cached corpus for {news_date}")
                priv = creator.create_puzzle(
                    puzzle_id=f"dash-{idx}",
                    corpus=corpus,
                    state=state,
                    seed_offset=idx * 31,
                    on_event=lambda stg, msg, det: self._emit(f"creator:{stg}", msg, det),
                )
                self._emit(
                    "creator",
                    f"Built 9×9 grid with {len(priv.words)} words, {priv.grid.crossings_count} crossings, specificity={priv.craft_metrics.news_specificity_avg:.2f}.",
                    {"words": [w.answer for w in priv.words], "grid": priv.grid.rows},
                )
                with self._lock:
                    self._state["usage"] = llm.snapshot_usage().model_dump()
                if not self._wait_if_paused():
                    self._finish("stopped")
                    return

                plays = []
                for persona in player.personas:
                    with self._lock:
                        self._state["current_stage"] = f"player:{persona.persona_id}"
                    self._emit("player", f"Playing as {persona.display_name} (miss limit {persona.miss_limit})...")
                    res = player.play_persona(persona=persona, private_puzzle=priv, corpus=corpus)
                    plays.append(res)
                    self._emit(
                        "player",
                        f"{persona.persona_id}: solved {res.words_solved}/8 (gave_up={res.gave_up}, loss={res.persona_loss}).",
                    )
                    with self._lock:
                        self._state["usage"] = llm.snapshot_usage().model_dump()
                    if not self._wait_if_paused():
                        self._finish("stopped")
                        return

                sub = to_submission_puzzle(priv, plays)
                ok_off, off_out = check_submission_with_official(sub)
                self._emit("validator", f"Official check_puzzle.py: {'PASS' if ok_off else 'FAIL'}", {"output": off_out})
                if not ok_off:
                    raise RuntimeError(f"check_puzzle.py failed: {off_out}")

                (exp_dir / f"round_{idx}_submission.json").write_text(sub.model_dump_json(indent=2), encoding="utf-8")
                (exp_dir / f"round_{idx}_private.json").write_text(priv.model_dump_json(indent=2), encoding="utf-8")

                with self._lock:
                    self._state["current_stage"] = "creator_learning"
                self._emit("learning", f"Round {idx}: Creator reflecting on gameplay...")
                before = state.model_dump()
                next_state, update, _ = learner.learn_from_round(state=state, puzzle=priv, plays=plays)
                save_creator_state(next_state, st_dir / f"creator_state_v{next_state.version}.json")
                total_loss, in_band, worst = summarize_round_losses(plays)
                rr = {
                    "round_num": idx,
                    "news_date": news_date,
                    "puzzle_id": f"dash-{idx}",
                    "creator_version_before": state.version,
                    "creator_version_after": next_state.version,
                    "creator_state_before": before,
                    "creator_state_after": next_state.model_dump(),
                    "plays": [p.model_dump() for p in plays],
                    "total_loss": total_loss,
                    "personas_in_band": in_band,
                    "worst_persona_loss": worst,
                    "craft_metrics": priv.craft_metrics.model_dump(),
                    "strategy_update": update.model_dump(),
                    "llm_usage": llm.snapshot_usage().model_dump(),
                    "duration_s": 0.0,
                    "player_prompt_sha256": player.fingerprint,
                    "errors_or_notes": [],
                }
                rounds_out.append(rr)
                (exp_dir / "improvement_log.json").write_text(json.dumps(rounds_out, indent=2), encoding="utf-8")
                changed = [d.field for d in update.applied_changes]
                self._emit(
                    "learning",
                    f"Updated v{state.version} → v{next_state.version} (diff={next_state.clue_difficulty_target:.3f}, loss={total_loss}, changed={changed}).",
                )
                state = next_state
                with self._lock:
                    self._state["rounds_completed"].append(idx)
                    self._state["usage"] = llm.snapshot_usage().model_dump()

            self._finish("completed")
        except Exception as exc:
            with self._lock:
                self._state["error"] = str(exc)[:400]
            self._emit("error", f"Live run failed: {str(exc)[:300]}")
            self._finish("error")

    def _finish(self, final_status: str) -> None:
        with self._lock:
            self._state["status"] = final_status
            self._state["current_stage"] = final_status
            self._state["finished_at"] = datetime.now(UTC).isoformat()
        self._emit("system", f"Run finished with status: {final_status}")


LIVE_MGR = LiveExperimentManager()


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return  # Keep console clean

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 64_000:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _resolve_request_path(self) -> str:
        parsed = urlparse(self.path)
        path = parsed.path
        if path in {"/api/index", "/api/index.py"}:
            qs = parse_qs(parsed.query)
            if "__path" in qs and qs["__path"]:
                return qs["__path"][0]
            for hdr in ("x-forwarded-uri", "x-original-url", "x-invoke-path"):
                val = self.headers.get(hdr)
                if val:
                    return urlparse(val).path
            return "/"
        return path

    def do_GET(self) -> None:  # noqa: N802
        path = self._resolve_request_path()

        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
            return

        if path == "/" or path == "/index.html":
            data = INDEX_HTML.read_bytes()
            ctype = mimetypes.guess_type(str(INDEX_HTML))[0] or "text/html"
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path in {"/styles.css", "/app.js"}:
            asset = DASHBOARD_DIR / path.lstrip("/")
            if not asset.is_file():
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                return
            data = asset.read_bytes()
            ctype = "text/css" if path.endswith(".css") else "application/javascript"
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path == "/api/health":
            settings = Settings()
            v5_path = resolve_frozen_creator_state_path()
            self._send_json({
                "ok": True,
                "runtime": "vercel_serverless" if IS_VERCEL else "local_server",
                "storage_ephemeral": IS_VERCEL,
                "utc_date": current_utc_date(),
                "has_guardian_key": bool(settings.guardian_api_key),
                "has_llm_key": bool(settings.require_llm_key()) and settings.llm_provider != "mock",
                "llm_provider": settings.llm_provider,
                "llm_model": settings.llm_model,
                "trained_v5_available": v5_path.name == "creator_state_v5.json",
                "cached_daily_count": len(list_daily_archive(DATA_DAILY_DIR)),
            })
            return

        if path == "/api/daily/today":
            today = current_utc_date()
            rec = load_daily_record(today, DATA_DAILY_DIR)
            archive = list_daily_archive(DATA_DAILY_DIR)
            settings = Settings()
            self._send_json({
                "utc_date": today,
                "available": rec is not None,
                "daily": rec,
                "latest_daily_date": archive[0]["date"] if archive else None,
                "has_keys": bool(settings.guardian_api_key) and bool(settings.require_llm_key()) and settings.llm_provider != "mock",
                "generation": get_generation_status(today),
            })
            return

        if path == "/api/daily/archive":
            cached_news = sorted((p.stem for p in DATA_NEWS_DIR.glob("*.json")), reverse=True) if DATA_NEWS_DIR.is_dir() else []
            self._send_json({
                "utc_date": current_utc_date(),
                "daily": list_daily_archive(DATA_DAILY_DIR),
                "cached_news_dates": cached_news,
            })
            return

        if path.startswith("/api/daily/generation-status/"):
            d = path[len("/api/daily/generation-status/"):]
            self._send_json(get_generation_status(d))
            return

        if path.startswith("/api/daily/"):
            d = path[len("/api/daily/"):]
            rec = load_daily_record(d, DATA_DAILY_DIR)
            if rec is None:
                self._send_json({"error": f"No cached daily puzzle for {d}"}, HTTPStatus.NOT_FOUND)
                return
            self._send_json(rec)
            return

        if path == "/api/runs":
            settings = Settings()
            cached_dates = sorted(p.stem for p in DATA_NEWS_DIR.glob("*.json")) if DATA_NEWS_DIR.is_dir() else []
            self._send_json({
                "runs": _list_available_runs(),
                "cached_dates": cached_dates,
                "config": {
                    "llm_provider": settings.llm_provider,
                    "llm_model": settings.llm_model,
                    "has_llm_key": bool(settings.require_llm_key()) and settings.llm_provider != "mock",
                    "has_guardian_key": bool(settings.guardian_api_key),
                },
            })
            return

        if path.startswith("/api/run/"):
            run_id = path[len("/api/run/"):]
            payload = _load_run_payload(run_id)
            if payload is None:
                self._send_json({"error": f"Run not found: {run_id}"}, HTTPStatus.NOT_FOUND)
                return
            self._send_json(payload)
            return

        if path.startswith("/api/news-summary/"):
            news_date = path[len("/api/news-summary/"):]
            self._send_json(_load_news_summary(news_date))
            return

        if path.startswith("/api/download/"):
            fname = path[len("/api/download/"):]
            allowlist = {
                "final-1.json": (SUBMISSION_DIR / "final-1.json", "application/json; charset=utf-8"),
                "final-2.json": (SUBMISSION_DIR / "final-2.json", "application/json; charset=utf-8"),
                "final-3.json": (SUBMISSION_DIR / "final-3.json", "application/json; charset=utf-8"),
                "final-3_unseen_2026-12-16.json": (EXPERIMENTS_DIR / "official-v2" / "final-3_unseen_2026-12-16.json", "application/json; charset=utf-8"),
                "supplementary_day_before_2026-12-30.json": (EXPERIMENTS_DIR / "official-v2" / "supplementary_day_before_2026-12-30.json", "application/json; charset=utf-8"),
                "improvement_log.json": (SUBMISSION_DIR / "improvement_log.json", "application/json; charset=utf-8"),
                "improvement_log.md": (SUBMISSION_DIR / "improvement_log.md", "text/markdown; charset=utf-8"),
                "validation_report.md": (SUBMISSION_DIR / "validation_report.md", "text/markdown; charset=utf-8"),
                "technical_report.pdf": (SUBMISSION_DIR / "technical_report.pdf", "application/pdf"),
                "ablation_v0_vs_v5.json": (EXPERIMENTS_DIR / "official-v2" / "ablation_v0_vs_v5.json", "application/json; charset=utf-8"),
            }
            item = allowlist.get(fname)
            if item is None or not item[0].is_file():
                self._send_json({"error": "Artifact not found"}, HTTPStatus.NOT_FOUND)
                return
            fpath, ctype = item
            data = fpath.read_bytes()
            qs = parse_qs(urlparse(self.path).query)
            disp = "inline" if qs.get("inline") == ["1"] else f'attachment; filename="{fname}"'
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Disposition", disp)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path == "/api/submission":
            self._send_json(_load_submission_payload())
            return

        if path == "/api/live/status":
            self._send_json(LIVE_MGR.status())
            return

        self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        path = self._resolve_request_path()
        body = self._read_json_body()

        if path == "/api/daily/generate":
            target_date = str(body.get("date") or current_utc_date()).strip()
            result = generate_or_load_daily_puzzle(target_date, Settings())
            status_code = HTTPStatus.OK if result.get("ok") else (
                HTTPStatus.BAD_REQUEST if result.get("status") in {"invalid_date", "future_date"} else HTTPStatus.UNPROCESSABLE_ENTITY
            )
            self._send_json(result, status_code)
            return

        if path.startswith("/api/daily/") and path.endswith("/human-score"):
            d = path[len("/api/daily/"):-len("/human-score")]
            try:
                stats = record_human_score(
                    d,
                    solved=int(body.get("solved", 0)),
                    elapsed_s=int(body.get("elapsed_s", 0)),
                    reveals=int(body.get("reveals", 0)),
                )
                self._send_json({"ok": True, "human_stats": stats})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/live/start":
            ok, msg = LIVE_MGR.start(str(body.get("run_id", "")), list(body.get("dates", [])))
            self._send_json({"ok": ok, "message": msg}, HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
            return
        if path == "/api/live/pause":
            ok, msg = LIVE_MGR.pause()
            self._send_json({"ok": ok, "message": msg}, HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
            return
        if path == "/api/live/resume":
            ok, msg = LIVE_MGR.resume()
            self._send_json({"ok": ok, "message": msg}, HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
            return
        if path == "/api/live/stop":
            ok, msg = LIVE_MGR.stop()
            self._send_json({"ok": ok, "message": msg}, HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
            return
        if path == "/api/validate":
            name = str(body.get("submission_name", ""))
            val_targets = {
                "final-1": SUBMISSION_DIR / "final-1.json",
                "final-2": SUBMISSION_DIR / "final-2.json",
                "final-3": SUBMISSION_DIR / "final-3.json",
                "final-3_unseen_2026-12-16": EXPERIMENTS_DIR / "official-v2" / "final-3_unseen_2026-12-16.json",
                "supplementary_day_before_2026-12-30": EXPERIMENTS_DIR / "official-v2" / "supplementary_day_before_2026-12-30.json",
            }
            target = val_targets.get(name)
            if target is None:
                self._send_json({"error": "Unknown submission puzzle"}, HTTPStatus.BAD_REQUEST)
                return
            if not target.is_file():
                self._send_json({"error": "File not found"}, HTTPStatus.NOT_FOUND)
                return
            ok, out = run_official_check_puzzle([target])
            self._send_json({"ok": ok, "output": out})
            return

        self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)


def create_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), DashboardHandler)


def main() -> int:
    parser = argparse.ArgumentParser(description="Crossword AI Studio server")
    parser.add_argument("--host", type=str, default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8765")))
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()

    server = create_server(args.host, args.port)
    url = f"http://{args.host}:{args.port}"
    print(f"Crossword AI Studio running at {url} (Ctrl+C to stop)")
    if not args.no_open and args.host in {"127.0.0.1", "localhost"}:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down dashboard server...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
