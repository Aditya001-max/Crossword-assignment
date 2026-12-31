"""Trusted deterministic scorer and strict DTO isolation builders (Private -> Public)."""

from __future__ import annotations

from src.schemas import (
    GRID_SIZE,
    GameplayResult,
    NewsCorpus,
    PersonaConfiguration,
    PersonaNewsItem,
    PersonaNewsView,
    PrivatePuzzle,
    PublicClue,
    PublicPuzzle,
    SubmissionAttempt,
    SubmissionPlay,
    SubmissionPuzzle,
)


def compute_persona_loss(words_solved: int) -> int:
    """Official difficulty loss: 0 if words_solved in {5, 6}, else distance from [5, 6]."""
    return max(0, 5 - words_solved, words_solved - 6)


def compute_total_loss(plays: list[GameplayResult]) -> int:
    return sum(p.persona_loss for p in plays)


def build_persona_news_view(
    corpus: NewsCorpus, persona: PersonaConfiguration
) -> PersonaNewsView:
    """Topic-gated reading list.

    STRICT FIREWALL: body_text is None for every article outside persona.full_article_topics!
    """
    allowed_full = set(persona.full_article_topics)
    items: list[PersonaNewsItem] = []
    for art in corpus.articles:
        body = art.body_text if art.topic in allowed_full else None
        items.append(
            PersonaNewsItem(
                article_id=art.article_id,
                topic=art.topic,
                title=art.title,
                body_text=body,
            )
        )
    return PersonaNewsView(
        persona_id=persona.persona_id,
        news_date=corpus.news_date,
        items=items,
    )


def build_public_puzzle(
    private_puzzle: PrivatePuzzle, solved_word_ids: set[str] | None = None
) -> PublicPuzzle:
    """Construct a player-safe PublicPuzzle that structurally omits all unrevealed answers.

    Only letters belonging to words inside `solved_word_ids` are revealed in the mask.
    """
    solved = solved_word_ids or set()
    rows = private_puzzle.grid.rows
    revealed_cells: set[tuple[int, int]] = set()
    for w in private_puzzle.words:
        if w.id not in solved:
            continue
        dr, dc = (0, 1) if w.direction == "across" else (1, 0)
        for i in range(len(w.answer)):
            revealed_cells.add((w.row - 1 + dr * i, w.col - 1 + dc * i))

    mask_rows: list[str] = []
    for r in range(GRID_SIZE):
        chars: list[str] = []
        for c in range(GRID_SIZE):
            ch = rows[r][c]
            if ch == "#":
                chars.append("#")
            elif (r, c) in revealed_cells:
                chars.append(ch)
            else:
                chars.append("_")
        mask_rows.append("".join(chars))

    clues: list[PublicClue] = []
    for w in private_puzzle.words:
        dr, dc = (0, 1) if w.direction == "across" else (1, 0)
        pattern_chars: list[str] = []
        revealed_count = 0
        for i in range(len(w.answer)):
            rc = (w.row - 1 + dr * i, w.col - 1 + dc * i)
            if rc in revealed_cells:
                pattern_chars.append(rows[rc[0]][rc[1]])
                revealed_count += 1
            else:
                pattern_chars.append("_")
        clues.append(
            PublicClue(
                id=w.id,
                direction=w.direction,
                row=w.row,
                col=w.col,
                length=len(w.answer),
                clue=w.clue,
                topic=w.topic,
                pattern_mask=" ".join(pattern_chars),
                revealed_crossings=revealed_count,
            )
        )
    return PublicPuzzle(
        puzzle_id=private_puzzle.puzzle_id,
        news_date=private_puzzle.news_date,
        empty_grid_mask=mask_rows,
        clues=clues,
    )


class TrustedScorer:
    """Holds the answer key strictly outside the Player Agent.

    Returns boolean correctness ONLY — never reveals unattempted or missed answers!
    """

    def __init__(self, private_puzzle: PrivatePuzzle) -> None:
        self._answers = {w.id: w.answer for w in private_puzzle.words}

    def check_guess(self, word_id: str, normalized_guess: str) -> bool:
        expected = self._answers.get(word_id)
        if expected is None:
            raise KeyError(f"Unknown word_id: {word_id}")
        return normalized_guess == expected


def to_submission_puzzle(
    private_puzzle: PrivatePuzzle, plays: list[GameplayResult]
) -> SubmissionPuzzle:
    """Serialize into the exact schema of sample_puzzle.json (no unsupported extra fields)."""
    return SubmissionPuzzle(
        puzzle_id=private_puzzle.puzzle_id,
        news_date=private_puzzle.news_date,
        grid=private_puzzle.grid.rows,
        words=private_puzzle.words,
        plays=[
            SubmissionPlay(
                persona=pl.persona,
                attempts=[SubmissionAttempt(word=a.word, guess=a.guess) for a in pl.attempts],
                gave_up=pl.gave_up,
                words_solved=pl.words_solved,
            )
            for pl in plays
        ],
    )
