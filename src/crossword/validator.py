"""Validation wrapper (mirrors official check_puzzle.py + subprocess check + craft audit)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from src.config import CHECK_PUZZLE_PATH
from src.schemas import (
    GRID_SIZE,
    PERSONA_LIMITS,
    VALID_TOPICS,
    WORD_COUNT,
    CraftMetrics,
    CrosswordWord,
    NewsEvidence,
    SubmissionPuzzle,
)

GENERIC_CLUE_PATTERNS = (
    re.compile(r"\ba word from today'?s news\b", re.IGNORECASE),
    re.compile(r"\bclue for\b", re.IGNORECASE),
    re.compile(r"\bfill in the blank\b", re.IGNORECASE),
    re.compile(r"\banswer is\b", re.IGNORECASE),
)

# Common abstract/generic filler nouns that weaken news-crossword identity (from official-v1 final-2 audit!)
GENERIC_FILLER_ANSWERS = frozenset({
    "SCRUTINY", "IDEALS", "PROSE", "GENRES", "SWEAT", "RESPITE", "IMPACT",
    "EFFORT", "CHANGE", "SYSTEM", "FACTOR", "RESULT", "ISSUE", "REPORT",
    "ASPECT", "REASON", "ACTION", "POLICY", "SECTOR", "STATUS", "PERIOD",
    "DETAIL", "FIGURE", "LEVEL", "POINT", "STAGE", "MODEL", "VALUE",
    "STYLE", "THEME", "TREND", "EVENT", "STORY", "MEDIA", "WORLD",
    "THING", "PLACE", "GROUP", "POWER", "STATE", "ORDER", "PROCESS",
    "MATTER", "MOMENT", "NATURE", "OPTION", "CHANCE", "CHOICE", "FUTURE",
    "PUBLIC", "RIGHT", "SENSE", "SHARE", "STUDY", "TERMS",
})


def clue_leaks_answer(answer: str, clue: str) -> bool:
    """Exact normalization rule from official check_puzzle.py (catches substring leaks too!)."""
    normalized_clue = re.sub(r"[^a-z]", "", clue.lower())
    return answer.lower() in normalized_clue


def validate_submission_dict(p: dict) -> list[str]:
    """In-process validator mirroring unmodified crossword-assignment/check_puzzle.py."""
    e: list[str] = []
    g = p.get("grid", [])
    if len(g) != GRID_SIZE or any(
        len(r) != GRID_SIZE or not re.fullmatch(r"[A-Z#]+", r) for r in g
    ):
        return ["grid must be 9 strings of 9 characters, A-Z or #"]

    def at(r: int, c: int) -> str:
        return g[r][c] if 0 <= r < GRID_SIZE and 0 <= c < GRID_SIZE else "#"

    runs: dict[str, tuple[str, int, int, str]] = {}
    n = 0
    for r in range(GRID_SIZE):
        for c in range(GRID_SIZE):
            if at(r, c) == "#":
                continue
            starts = []
            for d, dr, dc in (("across", 0, 1), ("down", 1, 0)):
                if at(r - dr, c - dc) == "#" and at(r + dr, c + dc) != "#":
                    w, y, x = "", r, c
                    while at(y, x) != "#":
                        w += at(y, x)
                        y += dr
                        x += dc
                    starts.append((d, w))
            if starts:
                n += 1
                for d, w in starts:
                    runs[f"{n}{d[0].upper()}"] = (d, r + 1, c + 1, w)

    raw_words = p.get("words", [])
    words = {w["id"]: w for w in raw_words}
    if len(raw_words) != WORD_COUNT or len(words) != WORD_COUNT:
        e.append(f"need exactly {WORD_COUNT} words with unique ids")
    if len({w["answer"] for w in raw_words}) != len(raw_words):
        e.append("duplicate answer")
    listed = {k: (w["direction"], w["row"], w["col"], w["answer"]) for k, w in words.items()}
    for k in runs.keys() | listed.keys():
        if runs.get(k) != listed.get(k):
            e.append(f"{k}: grid has {runs.get(k)}, words has {listed.get(k)}")

    cells = {(r, c) for r in range(GRID_SIZE) for c in range(GRID_SIZE) if g[r][c] != "#"}
    seen: set[tuple[int, int]] = set()
    todo = list(cells)[:1]
    while todo:
        r, c = todo.pop()
        if (r, c) in seen or (r, c) not in cells:
            continue
        seen.add((r, c))
        todo.extend([(r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)])
    if seen != cells:
        e.append("words are not all connected")

    date.fromisoformat(p["news_date"])
    if not p.get("puzzle_id"):
        e.append("puzzle_id is empty")

    for k, w in words.items():
        if len(w["answer"]) < 3:
            e.append(f"{k}: answer shorter than 3 letters")
        if w["topic"] not in VALID_TOPICS:
            e.append(f"{k}: unknown topic")
        if clue_leaks_answer(w["answer"], w["clue"]):
            e.append(f"{k}: clue contains the answer")
        s = w["source"]
        if not s["url"].startswith("http"):
            e.append(f"{k}: bad source url")
        if s["published_date"] != p["news_date"]:
            e.append(f"{k}: source is not from news_date")

    plays = p.get("plays", [])
    if sorted(x["persona"] for x in plays) != sorted(PERSONA_LIMITS):
        e.append("need one play per persona")
    for x in plays:
        who, streak, solved = x["persona"], 0, set()
        if who not in PERSONA_LIMITS:
            continue
        limit = PERSONA_LIMITS[who]  # type: ignore[index]
        for a in x["attempts"]:
            if a["word"] not in words:
                e.append(f"{who}: unknown word {a['word']}")
                continue
            if streak >= limit:
                e.append(f"{who}: kept playing after giving up")
                break
            if a["guess"] == words[a["word"]]["answer"]:
                solved.add(a["word"])
                streak = 0
            else:
                streak += 1
        if x["gave_up"] != (streak >= limit):
            e.append(f"{who}: gave_up does not match attempts")
        if x["words_solved"] != len(solved):
            e.append(f"{who}: words_solved should be {len(solved)}")
    return e


def run_official_check_puzzle(file_paths: list[Path]) -> tuple[bool, str]:
    """Invoke the unmodified official check_puzzle.py via subprocess (no __pycache__ writes!)."""
    if not CHECK_PUZZLE_PATH.exists():
        raise FileNotFoundError(f"Official validator not found: {CHECK_PUZZLE_PATH}")
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", str(CHECK_PUZZLE_PATH), *[str(p) for p in file_paths]],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    output = (proc.stdout + proc.stderr).strip()
    return proc.returncode == 0, output


def check_submission_with_official(puzzle: SubmissionPuzzle) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        tmp.write(puzzle.model_dump_json(indent=2))
        tmp_path = Path(tmp.name)
    try:
        return run_official_check_puzzle([tmp_path])
    finally:
        tmp_path.unlink(missing_ok=True)


def compute_craft_metrics(
    words: list[CrosswordWord],
    evidences: list[NewsEvidence],
    crossings_count: int,
    specificity_scores: list[float] | None = None,
) -> CraftMetrics:
    clue_lens = [len(w.clue.split()) for w in words]
    topic_counts: dict[str, int] = {}
    for w in words:
        topic_counts[w.topic] = topic_counts.get(w.topic, 0) + 1
    warnings: list[str] = []
    generic_ans_warnings: list[str] = []
    for w in words:
        if clue_leaks_answer(w.answer, w.clue):
            warnings.append(f"{w.id}: answer leak in clue")
        for pat in GENERIC_CLUE_PATTERNS:
            if pat.search(w.clue):
                warnings.append(f"{w.id}: generic clue template")
        wc = len(w.clue.split())
        if wc < 3:
            warnings.append(f"{w.id}: clue very short ({wc} words)")
        if w.answer.upper() in GENERIC_FILLER_ANSWERS:
            generic_ans_warnings.append(f"{w.id}: generic filler noun '{w.answer}'")
    spec_avg = (
        round(sum(specificity_scores) / max(len(specificity_scores), 1), 3)
        if specificity_scores
        else 0.7
    )
    return CraftMetrics(
        avg_clue_words=round(sum(clue_lens) / max(len(clue_lens), 1), 2),
        min_clue_words=min(clue_lens) if clue_lens else 0,
        max_clue_words=max(clue_lens) if clue_lens else 0,
        crossings_count=crossings_count,
        topic_counts=topic_counts,
        unique_sources=len({w.source.url for w in words}),
        headline_visible_count=sum(1 for ev in evidences if ev.headline_contains_answer),
        answer_length_avg=round(sum(len(w.answer) for w in words) / max(len(words), 1), 2),
        news_specificity_avg=spec_avg,
        generic_clue_warnings=warnings,
        generic_answer_warnings=generic_ans_warnings,
    )
