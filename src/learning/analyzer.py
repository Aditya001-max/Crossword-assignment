"""Deterministic gameplay analyzer (strictly separates attempted misses from unattempted words!)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from src.schemas import GameplayResult, PrivatePuzzle


@dataclass
class GameplayAnalysis:
    total_loss: int
    personas_in_band: int
    worst_persona_loss: int
    per_persona_summary: dict[str, dict]
    topic_solve_rate: dict[str, str]
    headline_visible_rate: str
    headline_hidden_rate: str
    zero_crossing_miss_count: int
    attempted_misses: list[dict] = field(default_factory=list)
    unattempted_word_ids: dict[str, list[str]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "total_loss": self.total_loss,
            "personas_in_band": self.personas_in_band,
            "worst_persona_loss": self.worst_persona_loss,
            "per_persona_summary": self.per_persona_summary,
            "topic_solve_rate": self.topic_solve_rate,
            "headline_visible_rate": self.headline_visible_rate,
            "headline_hidden_rate": self.headline_hidden_rate,
            "zero_crossing_miss_count": self.zero_crossing_miss_count,
            "attempted_misses": self.attempted_misses,
            "unattempted_word_ids": self.unattempted_word_ids,
        }


def analyze_gameplay(puzzle: PrivatePuzzle, plays: list[GameplayResult]) -> GameplayAnalysis:
    all_word_ids = [w.id for w in puzzle.words]
    word_by_id = {w.id: w for w in puzzle.words}

    total_loss = sum(p.persona_loss for p in plays)
    in_band = sum(1 for p in plays if p.persona_loss == 0)
    worst = max((p.persona_loss for p in plays), default=0)

    topic_hits: dict[str, list[int]] = defaultdict(list)
    hv_hits: list[int] = []
    hh_hits: list[int] = []
    zero_cr_misses = 0
    per_persona: dict[str, dict] = {}
    misses: list[dict] = []
    unattempted_map: dict[str, list[str]] = {}

    for play in plays:
        attempted_ids = {a.word for a in play.attempts}
        unattempted = [wid for wid in all_word_ids if wid not in attempted_ids]
        unattempted_map[play.persona] = unattempted

        status = (
            "target"
            if play.persona_loss == 0
            else ("too_hard" if play.words_solved < 5 else "too_easy")
        )
        per_persona[play.persona] = {
            "words_solved": play.words_solved,
            "persona_loss": play.persona_loss,
            "status": status,
            "gave_up": play.gave_up,
            "premature_give_up": play.premature_give_up,
            "streak_at_end": play.streak_at_end,
            "attempted_count": len(play.attempts),
            "unattempted_count": len(unattempted),
            "empty_guesses": sum(1 for a in play.attempts if a.guess == ""),
        }
        for a in play.attempts:
            ok_val = 1 if a.is_correct else 0
            topic_hits[a.topic].append(ok_val)
            if a.headline_visible:
                hv_hits.append(ok_val)
            else:
                hh_hits.append(ok_val)
            if not a.is_correct:
                if a.revealed_crossings_at_attempt == 0:
                    zero_cr_misses += 1
                w = word_by_id[a.word]
                misses.append(
                    {
                        "persona": play.persona,
                        "word": a.word,
                        "topic": a.topic,
                        "length": len(w.answer),
                        "guess_was_empty": a.guess == "",
                        "revealed_crossings": a.revealed_crossings_at_attempt,
                        "headline_visible": a.headline_visible,
                    }
                )

    def _fmt(vals: list[int]) -> str:
        return f"{sum(vals)}/{len(vals)}" if vals else "0/0 (no attempts)"

    return GameplayAnalysis(
        total_loss=total_loss,
        personas_in_band=in_band,
        worst_persona_loss=worst,
        per_persona_summary=per_persona,
        topic_solve_rate={t: _fmt(v) for t, v in sorted(topic_hits.items())},
        headline_visible_rate=_fmt(hv_hits),
        headline_hidden_rate=_fmt(hh_hits),
        zero_crossing_miss_count=zero_cr_misses,
        attempted_misses=misses,
        unattempted_word_ids=unattempted_map,
    )
