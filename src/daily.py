"""Real Daily Puzzle generation, single-flight caching, archive & isolated human stats.

Design guarantees:
- Consistent UTC timezone matching Guardian Open Platform `use-date=published`.
- Strictly one cached puzzle per date under `data/daily/<YYYY-MM-DD>.json`.
- Per-date threading lock prevents duplicate API calls under concurrent visitors.
- Uses frozen trained CreatorState (`official-v2` V5); NEVER mutates CreatorState.
- Stores real timestamped execution events (news, candidates, drops, grid, clues, players, validator).
- Human gameplay stats live separately in `data/daily_human_stats.json` and never feed AI training.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.agents import CreatorAgent, FixedPlayerAgent
from src.config import (
    CONFIG_DIR,
    DAILY_HUMAN_STATS_PATH,
    DATA_DAILY_DIR,
    DATA_NEWS_DIR,
    STATE_DIR,
    Settings,
    redact_secret,
)
from src.crossword import check_submission_with_official
from src.evaluation import summarize_round_losses, to_submission_puzzle
from src.learning import load_creator_state
from src.llm import build_llm_client
from src.news import GuardianNewsClient, load_corpus

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_GLOBAL_LOCK = threading.Lock()
_DATE_LOCKS: dict[str, threading.Lock] = {}
_GEN_STATUS: dict[str, dict[str, Any]] = {}


def current_utc_date() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def _get_date_lock(news_date: str) -> threading.Lock:
    with _GLOBAL_LOCK:
        if news_date not in _DATE_LOCKS:
            _DATE_LOCKS[news_date] = threading.Lock()
        return _DATE_LOCKS[news_date]


def resolve_frozen_creator_state_path() -> Path:
    """Prefer the trained official-v2 frozen V5 state; fallback to V0 baseline."""
    v5 = STATE_DIR / "runs" / "official-v2" / "creator_state_v5.json"
    if v5.is_file():
        return v5
    return CONFIG_DIR / "creator_state_v0.json"


def _human_stats_read() -> dict[str, Any]:
    if not DAILY_HUMAN_STATS_PATH.is_file():
        return {}
    try:
        return json.loads(DAILY_HUMAN_STATS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_human_stats(news_date: str) -> dict[str, Any]:
    raw = _human_stats_read().get(news_date)
    if not raw:
        return {"plays": 0, "avg_solved": None, "avg_time_s": None, "best_solved": None}
    plays = int(raw.get("plays", 0))
    return {
        "plays": plays,
        "avg_solved": round(raw["total_solved"] / plays, 2) if plays else None,
        "avg_time_s": round(raw["total_time_s"] / plays, 1) if plays else None,
        "best_solved": int(raw.get("best_solved", 0)) if plays else None,
    }


def record_human_score(news_date: str, solved: int, elapsed_s: int, reveals: int = 0) -> dict[str, Any]:
    """Persist anonymous aggregate human score — strictly isolated from Creator/Player."""
    if not DATE_RE.fullmatch(news_date):
        raise ValueError("Invalid date format")
    solved_i = max(0, min(8, int(solved)))
    elapsed_i = max(0, min(86_400, int(elapsed_s)))
    reveals_i = max(0, min(81, int(reveals)))
    with _GLOBAL_LOCK:
        all_stats = _human_stats_read()
        entry = all_stats.get(news_date, {"plays": 0, "total_solved": 0, "total_time_s": 0, "total_reveals": 0, "best_solved": 0})
        entry["plays"] += 1
        entry["total_solved"] += solved_i
        entry["total_time_s"] += elapsed_i
        entry["total_reveals"] += reveals_i
        entry["best_solved"] = max(int(entry.get("best_solved", 0)), solved_i)
        all_stats[news_date] = entry
        DAILY_HUMAN_STATS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = DAILY_HUMAN_STATS_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(all_stats, indent=2), encoding="utf-8")
        tmp.replace(DAILY_HUMAN_STATS_PATH)
    return get_human_stats(news_date)


def load_daily_record(news_date: str, daily_dir: Path = DATA_DAILY_DIR) -> dict[str, Any] | None:
    if not DATE_RE.fullmatch(news_date):
        return None
    path = daily_dir / f"{news_date}.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    data["human_stats"] = get_human_stats(news_date)
    return data


def list_daily_archive(daily_dir: Path = DATA_DAILY_DIR) -> list[dict[str, Any]]:
    if not daily_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(daily_dir.glob("*.json"), reverse=True):
        if not DATE_RE.fullmatch(p.stem):
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        plays = d.get("submission", {}).get("plays", [])
        scores = {pl["persona"]: pl["words_solved"] for pl in plays}
        out.append({
            "date": p.stem,
            "puzzle_id": d.get("submission", {}).get("puzzle_id", f"daily-{p.stem}"),
            "mode": d.get("mode", "daily_frozen_v5"),
            "creator_version": d.get("creator_version"),
            "scores": scores,
            "total_loss": d.get("total_loss"),
            "in_band": d.get("in_band"),
            "validation_ok": bool(d.get("validation", {}).get("ok")),
            "generated_at": d.get("generated_at"),
            "human_stats": get_human_stats(p.stem),
        })
    return out


def get_generation_status(news_date: str) -> dict[str, Any]:
    with _GLOBAL_LOCK:
        st = _GEN_STATUS.get(news_date)
        if st is None:
            return {"status": "idle", "date": news_date, "events": [], "error": None}
        return json.loads(json.dumps(st))


def _update_gen_status(news_date: str, status: str, stage: str = "", error: str | None = None) -> None:
    with _GLOBAL_LOCK:
        st = _GEN_STATUS.setdefault(news_date, {"status": status, "date": news_date, "stage": stage, "events": [], "error": None})
        st["status"] = status
        if stage:
            st["stage"] = stage
        st["error"] = error


def _append_gen_event(news_date: str, kind: str, message: str, detail: dict[str, Any] | None = None) -> None:
    ev = {
        "ts": datetime.now(UTC).strftime("%H:%M:%S"),
        "kind": kind,
        "message": message,
        "detail": detail or {},
    }
    with _GLOBAL_LOCK:
        st = _GEN_STATUS.setdefault(news_date, {"status": "running", "date": news_date, "stage": kind, "events": [], "error": None})
        st["stage"] = kind
        st["events"].append(ev)


def _corpus_headlines_summary(corpus_articles: list[Any]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    headlines: list[dict[str, str]] = []
    for a in corpus_articles:
        counts[a.topic] = counts.get(a.topic, 0) + 1
        headlines.append({
            "article_id": a.article_id,
            "topic": a.topic,
            "title": a.title,
            "url": a.url,
            "published_date": a.published_date,
        })
    return {"total_articles": len(headlines), "topic_counts": counts, "headlines": headlines}


def generate_or_load_daily_puzzle(
    news_date: str,
    settings: Settings | None = None,
    daily_dir: Path = DATA_DAILY_DIR,
    news_dir: Path = DATA_NEWS_DIR,
) -> dict[str, Any]:
    """Thread-safe single-flight daily generator. Cached per UTC date; never mutates CreatorState."""
    if not DATE_RE.fullmatch(news_date):
        return {"ok": False, "status": "invalid_date", "date": news_date, "error": "Date must be YYYY-MM-DD."}
    if news_date > current_utc_date():
        return {"ok": False, "status": "future_date", "date": news_date, "error": f"Future date {news_date} is not allowed (today UTC is {current_utc_date()})."}

    cached = load_daily_record(news_date, daily_dir)
    if cached is not None:
        return {"ok": True, "status": "cached", "date": news_date, "record": cached}

    lock = _get_date_lock(news_date)
    with lock:
        # Double-check after acquiring per-date lock (prevents duplicate API spend!)
        cached = load_daily_record(news_date, daily_dir)
        if cached is not None:
            return {"ok": True, "status": "cached", "date": news_date, "record": cached}

        cfg = settings or Settings()
        llm_key = cfg.require_llm_key()
        if cfg.llm_provider == "mock" or not llm_key:
            return {
                "ok": False,
                "status": "missing_keys",
                "date": news_date,
                "error": "Configure LLM_PROVIDER and API key in .env to generate live daily puzzles.",
            }

        with _GLOBAL_LOCK:
            _GEN_STATUS[news_date] = {"status": "running", "date": news_date, "stage": "news", "events": [], "error": None}

        try:
            # 1. Load cached corpus or fetch verified UTC articles from Guardian
            corpus = load_corpus(news_date, news_dir)
            if corpus is None:
                if not cfg.guardian_api_key:
                    raise RuntimeError("GUARDIAN_API_KEY is missing in .env.")
                _append_gen_event(news_date, "news", f"Fetching verified Guardian news for {news_date} (UTC)...")
                guardian = GuardianNewsClient(api_key=cfg.guardian_api_key, timeout_s=cfg.request_timeout_s, cache_dir=news_dir)
                corpus = guardian.fetch_day(news_date, per_topic=8)
            else:
                _append_gen_event(news_date, "news", f"Loaded cached Guardian corpus for {news_date} ({len(corpus.articles)} articles).")

            # 2. Load frozen trained Creator V5 (never mutates!)
            state_path = resolve_frozen_creator_state_path()
            state = load_creator_state(state_path)
            llm = build_llm_client(cfg)
            creator = CreatorAgent(llm=llm, temperature=cfg.creator_temperature, seed=cfg.random_seed)
            player = FixedPlayerAgent(llm=llm, temperature=cfg.player_temperature)

            _append_gen_event(
                news_date,
                "system",
                f"Frozen Creator v{state.version} ({state_path.name}) + Fixed Player ({player.fingerprint[:12]}...) initialized using {llm.model_name}.",
            )

            priv = creator.create_puzzle(
                puzzle_id=f"daily-{news_date}",
                corpus=corpus,
                state=state,
                seed_offset=int(news_date.replace("-", "")) % 997,
                on_event=lambda stg, msg, det: _append_gen_event(news_date, stg, msg, det),
            )

            # 3. Fixed 3-persona gameplay (bounded per-persona retry; strictly isolated DTOs, zero answer leakage)
            plays = []
            for persona in player.personas:
                _append_gen_event(news_date, "player", f"Running {persona.display_name} (miss limit {persona.miss_limit})...")
                res = None
                last_p_err: Exception | None = None
                for p_attempt in range(2):
                    try:
                        res = player.play_persona(persona=persona, private_puzzle=priv, corpus=corpus)
                        break
                    except Exception as p_exc:
                        last_p_err = p_exc
                        if p_attempt == 0:
                            _append_gen_event(news_date, "player", f"Retrying {persona.display_name} after transient error: {str(p_exc)[:120]}")
                if res is None:
                    raise RuntimeError(f"Player persona {persona.persona_id} failed after retry: {last_p_err}")
                plays.append(res)
                _append_gen_event(
                    news_date,
                    "player",
                    f"{persona.display_name}: solved {res.words_solved}/8 (gave_up={res.gave_up}, loss={res.persona_loss}).",
                    {"persona": persona.persona_id, "words_solved": res.words_solved, "gave_up": res.gave_up, "loss": res.persona_loss},
                )

            # 4. Official validator check
            sub = to_submission_puzzle(priv, plays)
            ok_off, off_out = check_submission_with_official(sub)
            _append_gen_event(news_date, "validator", f"Official check_puzzle.py: {'PASS' if ok_off else 'FAIL'}", {"output": off_out})
            if not ok_off:
                raise RuntimeError(f"Generated puzzle failed official check_puzzle.py: {off_out}")

            total_loss, in_band, worst = summarize_round_losses(plays)
            usage = llm.snapshot_usage().model_dump()
            events = get_generation_status(news_date)["events"]

            record = {
                "date": news_date,
                "mode": "daily_frozen_v5",
                "generated_at": datetime.now(UTC).isoformat(),
                "timezone_convention": "UTC",
                "creator_version": state.version,
                "creator_state_source": state_path.name,
                "player_prompt_sha256": player.fingerprint,
                "total_loss": total_loss,
                "in_band": in_band,
                "worst_persona_loss": worst,
                "submission": sub.model_dump(),
                "private": priv.model_dump(),
                "events": events,
                "usage": usage,
                "validation": {"ok": ok_off, "output": off_out},
                "news_summary": _corpus_headlines_summary(corpus.articles),
            }

            daily_dir.mkdir(parents=True, exist_ok=True)
            out_path = daily_dir / f"{news_date}.json"
            tmp = daily_dir / f"{news_date}.json.tmp"
            tmp.write_text(json.dumps(record, indent=2), encoding="utf-8")
            tmp.replace(out_path)

            record["human_stats"] = get_human_stats(news_date)
            _update_gen_status(news_date, "completed", "completed")
            return {"ok": True, "status": "generated", "date": news_date, "record": record}

        except Exception as exc:
            safe_msg = redact_secret(str(exc), cfg.guardian_api_key)
            safe_msg = redact_secret(safe_msg, llm_key)[:400]
            kind = "insufficient_news" if ("No verified Guardian articles" in safe_msg or "missing required persona topics" in safe_msg or "Only " in safe_msg) else "error"
            _append_gen_event(news_date, "error", safe_msg)
            _update_gen_status(news_date, kind, kind, safe_msg)
            return {"ok": False, "status": kind, "date": news_date, "error": safe_msg}
