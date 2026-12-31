"""Runtime Agent 2: Fixed, Immutable Crossword Player Agent.

Strict guarantees:
- Single agent implementation parameterized by 3 frozen PersonaConfiguration objects.
- ZERO memory between puzzles (fresh state initialized on every play_puzzle call).
- ZERO answer access: only receives PublicPuzzle (masked grid) + PersonaNewsView
  (full article body ONLY for persona.full_article_topics; headlines only otherwise).
- Immutable prompt template hashed via SHA-256 and recorded in every run manifest.
- Deterministic single-pass clue selection (own topic first -> most revealed crossings ->
  shortest length -> ID). Stops immediately when consecutive miss streak == miss_limit.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel

from src.config import CONFIG_DIR, PROMPTS_DIR
from src.evaluation.scorer import (
    TrustedScorer,
    build_persona_news_view,
    build_public_puzzle,
    compute_persona_loss,
)
from src.llm import LLMClient
from src.news import wrap_untrusted_news
from src.schemas import (
    GameplayResult,
    GuessAttempt,
    NewsCorpus,
    PersonaConfiguration,
    PersonaNewsView,
    PrivatePuzzle,
    PublicClue,
    PublicPuzzle,
)

ALPHA_RE = re.compile(r"[^A-Z]")


class _PlayerGuess(BaseModel):
    guess: str


def load_personas(path: Path = CONFIG_DIR / "personas.json") -> list[PersonaConfiguration]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [PersonaConfiguration.model_validate(item) for item in raw]


def get_player_prompt_template() -> str:
    return (PROMPTS_DIR / "player_system.txt").read_text(encoding="utf-8")


def compute_player_fingerprint(personas: list[PersonaConfiguration]) -> str:
    """Stable SHA-256 hash proving Player prompt + persona configs NEVER change."""
    tmpl = get_player_prompt_template()
    cfg = json.dumps([p.model_dump() for p in personas], sort_keys=True)
    return hashlib.sha256((tmpl + "\n---\n" + cfg).encode("utf-8")).hexdigest()


def _select_next_clue(
    clues: list[PublicClue], attempted: set[str], persona: PersonaConfiguration
) -> PublicClue:
    """Fixed deterministic ordering: preferred topic first, most crossings, shortest, ID."""
    preferred = set(persona.full_article_topics)
    remaining = [c for c in clues if c.id not in attempted]
    remaining.sort(
        key=lambda c: (
            0 if c.topic in preferred else 1,
            -c.revealed_crossings,
            c.length,
            c.id,
        )
    )
    return remaining[0]


def _format_news_view(news_view: PersonaNewsView) -> str:
    lines: list[str] = []
    for item in news_view.items:
        if item.body_text is not None:
            lines.append(
                f"[{item.topic.upper()} - FULL ARTICLE]\n"
                f"Headline: {item.title}\n"
                f"{wrap_untrusted_news(item.article_id, item.body_text)}"
            )
        else:
            lines.append(
                f"[{item.topic.upper()} - HEADLINE ONLY]\n"
                f"{wrap_untrusted_news(item.article_id, item.title)}"
            )
    return "\n\n".join(lines)


def _normalize_guess(raw: str, expected_len: int) -> str:
    cleaned = ALPHA_RE.sub("", raw.upper())
    if not cleaned or len(cleaned) != expected_len:
        return ""
    return cleaned


class FixedPlayerAgent:
    """Immutable 3-persona Player Agent with strict structural isolation."""

    def __init__(
        self,
        llm: LLMClient,
        personas: list[PersonaConfiguration] | None = None,
        temperature: float = 0.0,
    ) -> None:
        self._llm = llm
        self.personas = personas if personas is not None else load_personas()
        self._temperature = temperature
        self._system_template = get_player_prompt_template()
        self.fingerprint = compute_player_fingerprint(self.personas)

    def _build_system_prompt(self, persona: PersonaConfiguration) -> str:
        return self._system_template.format(
            display_name=persona.display_name,
            persona_id=persona.persona_id,
            description=persona.description,
        )

    def _build_user_prompt(
        self,
        clue: PublicClue,
        news_view: PersonaNewsView,
        solved_summary: list[str],
        streak: int,
        persona: PersonaConfiguration,
    ) -> str:
        solved_txt = ", ".join(solved_summary) if solved_summary else "(none yet)"
        return (
            f"DATE: {news_view.news_date}\n"
            f"CURRENT CONSECUTIVE MISSES: {streak} (you give up at {persona.miss_limit})\n"
            f"WORDS YOU ALREADY SOLVED: {solved_txt}\n\n"
            f"TARGET CLUE:\n"
            f"- ID: {clue.id} ({clue.direction})\n"
            f"- Topic: {clue.topic}\n"
            f"- Length: {clue.length} letters\n"
            f"- Crossing pattern ('_' = unknown): {clue.pattern_mask}\n"
            f"- Clue: {clue.clue}\n\n"
            f"YOUR PERMITTED READING LIST:\n{_format_news_view(news_view)}\n\n"
            f'Return JSON {{"guess": "UPPERCASEWORD"}} with exactly {clue.length} letters, '
            f'or {{"guess": ""}} if you do not know.'
        )

    def play_persona(
        self,
        *,
        persona: PersonaConfiguration,
        private_puzzle: PrivatePuzzle,
        corpus: NewsCorpus,
    ) -> GameplayResult:
        """Play one puzzle as one persona with completely fresh state and zero answer access."""
        scorer = TrustedScorer(private_puzzle)
        news_view: PersonaNewsView = build_persona_news_view(corpus, persona)
        system_prompt = self._build_system_prompt(persona)
        headline_visible_by_id = {
            w.id: ev.headline_contains_answer
            for w, ev in zip(private_puzzle.words, private_puzzle.evidences, strict=True)
        }

        # Fresh per-puzzle memory (never persists across puzzles or personas!)
        solved_ids: set[str] = set()
        attempted_ids: set[str] = set()
        solved_summary: list[str] = []
        attempts: list[GuessAttempt] = []
        streak = 0

        while len(attempted_ids) < len(private_puzzle.words) and streak < persona.miss_limit:
            public_puzzle: PublicPuzzle = build_public_puzzle(private_puzzle, solved_ids)
            clue = _select_next_clue(public_puzzle.clues, attempted_ids, persona)
            user_prompt = self._build_user_prompt(clue, news_view, solved_summary, streak, persona)

            resp = self._llm.generate_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_model=_PlayerGuess,
                temperature=self._temperature,
                purpose=f"player_{persona.persona_id}",
            )
            guess = _normalize_guess(resp.guess, clue.length)
            is_correct = scorer.check_guess(clue.id, guess) if guess else False
            attempted_ids.add(clue.id)

            attempts.append(
                GuessAttempt(
                    word=clue.id,
                    guess=guess,
                    is_correct=is_correct,
                    revealed_crossings_at_attempt=clue.revealed_crossings,
                    topic=clue.topic,
                    headline_visible=headline_visible_by_id.get(clue.id, False),
                )
            )
            if is_correct:
                solved_ids.add(clue.id)
                solved_summary.append(f"{clue.id}={guess}")
                streak = 0
            else:
                streak += 1

        gave_up = streak >= persona.miss_limit
        words_solved = len(solved_ids)
        return GameplayResult(
            persona=persona.persona_id,
            attempts=attempts,
            gave_up=gave_up,
            words_solved=words_solved,
            streak_at_end=streak,
            persona_loss=compute_persona_loss(words_solved),
            premature_give_up=gave_up and words_solved < 5,
        )

    def play_all_personas(
        self, private_puzzle: PrivatePuzzle, corpus: NewsCorpus
    ) -> list[GameplayResult]:
        return [
            self.play_persona(persona=p, private_puzzle=private_puzzle, corpus=corpus)
            for p in self.personas
        ]
