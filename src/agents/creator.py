"""Runtime Agent 1: Self-Improving Crossword Creator Agent.

Uses CreatorState to:
1. Extract & verify evidence-grounded WordCandidates from a day's NewsCorpus.
2. Score candidates according to executable CreatorState parameters (causal link!).
3. Build a valid 9x9, 8-word, connected grid via deterministic joint DFS.
4. Refine clues using CreatorState.clue_style_rules & avoid_patterns, enforcing zero leaks.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from src.config import PROMPTS_DIR
from src.crossword import build_crossword_grid, clue_leaks_answer, compute_craft_metrics
from src.crossword.validator import GENERIC_FILLER_ANSWERS
from src.llm import LLMClient
from src.news import wrap_untrusted_news
from src.schemas import (
    CreatorState,
    CrosswordWord,
    NewsArticle,
    NewsCorpus,
    NewsEvidence,
    PrivatePuzzle,
    Topic,
    WordCandidate,
)

COMMON_LETTERS = set("ETAOINSRHDLU")
NORM_RE = re.compile(r"[^a-z0-9]+")


class _RawCandidate(BaseModel):
    answer: str
    article_id: str
    evidence_quote: str
    clue_draft: str
    familiarity_est: float = Field(ge=0.0, le=1.0, default=0.6)
    difficulty_est: float = Field(ge=0.0, le=1.0, default=0.5)
    news_specificity: float = Field(ge=0.0, le=1.0, default=0.7)


class _CandidateBatch(BaseModel):
    candidates: list[_RawCandidate]


class _ClueRevision(BaseModel):
    word_id: str
    clue: str


class _ClueRevisionBatch(BaseModel):
    revisions: list[_ClueRevision]


def _norm(text: str) -> str:
    return NORM_RE.sub(" ", text.lower()).strip()


def _evidence_in_article(quote: str, article: NewsArticle) -> bool:
    """Deterministic anti-hallucination check: quote must appear inside title or body."""
    nq = _norm(quote)
    if len(nq) < 8:
        return False
    haystack = _norm(f"{article.title} {article.body_text}")
    return nq in haystack


def _headline_contains_word(answer: str, title: str) -> bool:
    return bool(re.search(rf"\b{re.escape(answer.lower())}\b", title.lower()))


def compute_intersection_potential(answer: str, pool_answers: list[str]) -> float:
    """Estimate how easily an answer crosses the rest of the pool (letter overlap score)."""
    counts: Counter[str] = Counter()
    for other in pool_answers:
        if other != answer:
            counts.update(set(other))
    if not counts:
        return sum(1.0 for ch in set(answer) if ch in COMMON_LETTERS) / max(len(answer), 1)
    overlap = sum(counts[ch] for ch in set(answer))
    return round(overlap / max(len(pool_answers), 1), 3)


def score_candidate(cand: WordCandidate, state: CreatorState) -> float:
    """Executable scoring function driven directly by CreatorState parameters."""
    lo, hi = state.preferred_len_range
    alen = len(cand.answer)
    if lo <= alen <= hi:
        len_score = 1.0
    else:
        dist = min(abs(alen - lo), abs(alen - hi))
        len_score = max(0.0, 1.0 - 0.35 * dist)

    # Distance from target difficulty (tighter match scores higher)
    diff_score = 1.0 - min(1.0, abs(cand.difficulty_est - state.clue_difficulty_target) * 1.4)

    # Headline visibility alignment with headline_solvable_ratio
    hv_val = 1.0 if cand.headline_visible else 0.0
    hv_score = 1.0 - abs(hv_val - state.headline_solvable_ratio)

    # Familiarity weighted by familiarity_bias
    fam_score = cand.familiarity_est * state.familiarity_bias + (1.0 - state.familiarity_bias) * 0.5

    # Topic priority proportional to quota
    quota_w = state.topic_quotas.get(cand.topic, 0) / 8.0

    # Slight persona-specific adjustment (negative bias = make topic slightly easier/more familiar)
    persona_map = {
        "sports": "sports_fan",
        "entertainment": "entertainment_fan",
        "current_affairs": "current_affairs_fan",
    }
    p_bias = state.persona_difficulty_bias.get(persona_map.get(cand.topic, ""), 0.0)
    adj_fam = max(0.0, min(1.0, fam_score - p_bias * 0.25))

    # Strong bonus for concrete news-specific entities/events & penalty for generic dictionary fillers!
    generic_penalty = -1.8 if cand.answer in GENERIC_FILLER_ANSWERS else 0.0
    specificity_bonus = cand.news_specificity * 1.45

    return round(
        len_score * 1.0
        + diff_score * 1.2
        + hv_score * 0.85
        + adj_fam * 0.75
        + quota_w * 1.15
        + specificity_bonus
        + generic_penalty
        + min(cand.intersection_score, 4.0) * 0.35,
        4,
    )


def score_and_rank_candidates(
    candidates: list[WordCandidate], state: CreatorState
) -> list[WordCandidate]:
    answers = [c.answer for c in candidates]
    updated: list[WordCandidate] = []
    for c in candidates:
        inter = compute_intersection_potential(c.answer, answers)
        c2 = c.model_copy(update={"intersection_score": inter})
        c2 = c2.model_copy(update={"composite_score": score_candidate(c2, state)})
        updated.append(c2)
    updated.sort(key=lambda c: (-c.composite_score, c.answer))
    return updated


def format_creator_clue_rules(state: CreatorState) -> str:
    rules = "\n".join(f"- {r}" for r in state.clue_style_rules) or "- Keep clues clear and factual."
    avoids = "\n".join(f"- Avoid: {p}" for p in state.avoid_patterns)
    return (
        f"Target clue difficulty (0=very easy, 1=hard): {state.clue_difficulty_target:.2f}\n"
        f"Target fraction solvable from headline alone: {state.headline_solvable_ratio:.2f}\n"
        f"Preferred word lengths: {state.preferred_len_range[0]}-{state.preferred_len_range[1]}\n"
        f"Preferred topic counts (sum=8): {state.topic_quotas}\n"
        f"Clue style rules:\n{rules}"
        + (f"\nPatterns to avoid:\n{avoids}" if avoids else "")
    )


class CreatorAgent:
    """Self-improving Creator Agent driven strictly by CreatorState."""

    def __init__(self, llm: LLMClient, temperature: float = 0.25, seed: int = 42) -> None:
        self._llm = llm
        self._temperature = temperature
        self._seed = seed
        self._system_prompt = (PROMPTS_DIR / "creator_system.txt").read_text(encoding="utf-8")

    def _build_extraction_prompt(self, corpus: NewsCorpus, state: CreatorState) -> str:
        blocks = []
        for art in corpus.articles:
            blocks.append(
                f"[{art.article_id}] topic={art.topic} date={art.published_date}\n"
                f"Title: {art.title}\n"
                f"{wrap_untrusted_news(art.article_id, art.body_text[:900])}"
            )
        joined = "\n\n".join(blocks)
        return (
            f"Extract 30 to 40 diverse single-word crossword answer candidates from the "
            f"{corpus.news_date} news corpus below.\n"
            f"Aim for balanced coverage across sports, entertainment, current_affairs, and other.\n\n"
            f"CURRENT STRATEGY (v{state.version}):\n{format_creator_clue_rules(state)}\n\n"
            f"ARTICLES:\n{joined}"
        )

    def _filter_raw_candidates(
        self, raw: _CandidateBatch, corpus: NewsCorpus
    ) -> tuple[list[WordCandidate], dict[str, int]]:
        art_by_id = {a.article_id: a for a in corpus.articles}
        valid: list[WordCandidate] = []
        seen_answers: set[str] = set()
        drops: Counter[str] = Counter()
        for rc in raw.candidates:
            ans = rc.answer.strip().upper()
            if not re.fullmatch(r"[A-Z]{3,9}", ans):
                drops["invalid_format"] += 1
                continue
            if ans in seen_answers:
                drops["duplicate"] += 1
                continue
            art = art_by_id.get(rc.article_id)
            if art is None or art.published_date != corpus.news_date:
                drops["bad_article_or_date"] += 1
                continue
            clue = rc.clue_draft.strip()
            if not clue or clue_leaks_answer(ans, clue):
                drops["clue_leak_or_empty"] += 1
                continue
            if not _evidence_in_article(rc.evidence_quote, art):
                drops["unverified_quote"] += 1
                continue
            hv = _headline_contains_word(ans, art.title)
            ev = NewsEvidence(
                article_id=art.article_id,
                title=art.title,
                url=art.url,
                published_date=art.published_date,
                evidence_quote=rc.evidence_quote.strip()[:300],
                headline_contains_answer=hv,
            )
            valid.append(
                WordCandidate(
                    answer=ans,
                    topic=art.topic,  # trusted topic from corpus, never LLM guess
                    evidence=ev,
                    clue_draft=clue,
                    headline_visible=hv,
                    familiarity_est=rc.familiarity_est,
                    difficulty_est=rc.difficulty_est,
                    news_specificity=rc.news_specificity,
                )
            )
            seen_answers.add(ans)
        return valid, dict(drops)

    def _refine_clues(
        self,
        words: list[CrosswordWord],
        evidences: list[NewsEvidence],
        state: CreatorState,
    ) -> list[CrosswordWord]:
        ev_by_title = {e.title: e for e in evidences}
        items = []
        for w in words:
            ev = ev_by_title.get(w.source.title)
            quote = ev.evidence_quote if ev else ""
            items.append(
                f"- {w.id} ({w.direction}, len={len(w.answer)}, topic={w.topic}): "
                f"ANSWER={w.answer} | CURRENT_CLUE={w.clue} | EVIDENCE={wrap_untrusted_news(w.id, quote)}"
            )
        prompt = (
            f"Refine the 8 crossword clues below so they follow the current strategy and read cleanly "
            f"for a human player. Never include the answer (or any substring across spaces/punctuation!).\n\n"
            f"STRATEGY (v{state.version}):\n{format_creator_clue_rules(state)}\n\n"
            f"WORDS:\n" + "\n".join(items)
        )
        batch = self._llm.generate_json(
            system_prompt=self._system_prompt,
            user_prompt=prompt,
            response_model=_ClueRevisionBatch,
            temperature=self._temperature,
            purpose="creator_refine_clues",
        )
        rev_map = {r.word_id: r.clue.strip() for r in batch.revisions}
        out: list[CrosswordWord] = []
        for w in words:
            candidate_clue = rev_map.get(w.id, w.clue)
            if candidate_clue and not clue_leaks_answer(w.answer, candidate_clue):
                out.append(w.model_copy(update={"clue": candidate_clue}))
            else:
                # Safe fallback to pre-validated draft clue (already passed leak check!)
                out.append(w)
        return out

    def create_puzzle(
        self,
        *,
        puzzle_id: str,
        corpus: NewsCorpus,
        state: CreatorState,
        seed_offset: int = 0,
        refine_clues: bool = True,
        max_pool_attempts: int = 3,
        on_event: Callable[[str, str, dict[str, Any]], None] | None = None,
    ) -> PrivatePuzzle:
        """Create one validated PrivatePuzzle from a day's NewsCorpus using CreatorState."""

        def _emit(stage: str, message: str, detail: dict[str, Any] | None = None) -> None:
            if on_event is not None:
                on_event(stage, message, detail or {})

        topic_counts = Counter(a.topic for a in corpus.articles)
        _emit(
            "news",
            f"Loaded {len(corpus.articles)} verified articles for {corpus.news_date}.",
            {"news_date": corpus.news_date, "total_articles": len(corpus.articles), "topics": dict(topic_counts)},
        )

        last_err: Exception | None = None
        accumulated: dict[str, WordCandidate] = {}
        for attempt in range(max_pool_attempts):
            prompt = self._build_extraction_prompt(corpus, state)
            if attempt > 0:
                prompt += (
                    f"\n\nRETRY NOTE (attempt {attempt + 1}): Previous candidates could not form a "
                    f"connected 9x9, 8-word grid without accidental touching letters. Include more "
                    f"4-to-7-letter common words with lots of vowels and consonants (E, A, T, R, S, N, I, O)."
                )
            _emit(
                "candidates",
                f"Extracting grounded candidates (attempt {attempt + 1}/{max_pool_attempts}, Creator v{state.version})...",
            )
            try:
                raw_batch = self._llm.generate_json(
                    system_prompt=self._system_prompt,
                    user_prompt=prompt,
                    response_model=_CandidateBatch,
                    temperature=self._temperature,
                    purpose="creator_extract_candidates",
                )
            except Exception as exc:
                last_err = exc
                _emit("candidates", f"Candidate extraction retry on attempt {attempt + 1}: {str(exc)[:140]}")
                continue
            valid_cands, drops = self._filter_raw_candidates(raw_batch, corpus)
            # Merge across attempts to preserve valid grounded candidates & boost grid feasibility
            for vc in valid_cands:
                if vc.answer not in accumulated:
                    accumulated[vc.answer] = vc
            ranked = score_and_rank_candidates(list(accumulated.values()), state)
            dropped_total = sum(drops.values())
            _emit(
                "candidates",
                f"Verified {len(valid_cands)}/{len(raw_batch.candidates)} candidates ({dropped_total} dropped; pool={len(ranked)} unique).",
                {
                    "raw_count": len(raw_batch.candidates),
                    "accepted_count": len(valid_cands),
                    "pool_size": len(ranked),
                    "dropped_count": dropped_total,
                    "drop_reasons": drops,
                    "top_ranked": [
                        {
                            "answer": c.answer,
                            "topic": c.topic,
                            "score": c.composite_score,
                            "specificity": c.news_specificity,
                            "headline_visible": c.headline_visible,
                        }
                        for c in ranked[:12]
                    ],
                },
            )
            if len(ranked) < 8:
                last_err = RuntimeError(f"Only {len(ranked)} valid grounded candidates extracted.")
                continue
            try:
                grid_obj, words, placed_cands = build_crossword_grid(
                    ranked,
                    topic_quotas=state.topic_quotas,
                    min_crossings=state.min_crossings,
                    seed=self._seed + seed_offset + attempt * 97,
                    max_restarts=60 if attempt == 0 else 120,
                    max_seconds=3.0 if attempt == 0 else 6.0,
                )
                _emit(
                    "grid",
                    f"Constructed valid 9x9 grid with {len(words)} connected words and {grid_obj.crossings_count} crossings.",
                    {"words": [w.answer for w in words], "crossings": grid_obj.crossings_count},
                )
                evidences = [c.evidence for c in placed_cands]
                if refine_clues:
                    _emit("clues", "Refining clues against CreatorState style rules and leak checks...")
                    try:
                        words = self._refine_clues(words, evidences, state)
                    except Exception as exc:
                        # Safe fallback: pre-validated draft clues already passed leak + grounding checks!
                        _emit("clues", f"Clue refinement failed ({str(exc)[:100]}); using verified draft clues.")
                craft = compute_craft_metrics(
                    words,
                    evidences,
                    grid_obj.crossings_count,
                    specificity_scores=[c.news_specificity for c in placed_cands],
                )
                _emit(
                    "clues",
                    f"Finalized 8 grounded clues (specificity={craft.news_specificity_avg:.2f}, generic_warnings={len(craft.generic_answer_warnings)}).",
                    {"specificity": craft.news_specificity_avg, "generic_warnings": craft.generic_answer_warnings},
                )
                return PrivatePuzzle(
                    puzzle_id=puzzle_id,
                    news_date=corpus.news_date,
                    grid=grid_obj,
                    words=words,
                    evidences=evidences,
                    creator_version=state.version,
                    craft_metrics=craft,
                )
            except RuntimeError as exc:
                last_err = exc
                _emit("grid", f"Grid search retry needed on attempt {attempt + 1}: {str(exc)[:120]}")
                continue
        raise RuntimeError(
            f"Creator failed to build valid puzzle {puzzle_id} ({corpus.news_date}) after "
            f"{max_pool_attempts} attempts: {last_err}"
        )


def topic_distribution(words: list[CrosswordWord]) -> dict[Topic, int]:
    counts: dict[Topic, int] = {
        "sports": 0,
        "entertainment": 0,
        "current_affairs": 0,
        "other": 0,
    }
    for w in words:
        counts[w.topic] += 1
    return counts
