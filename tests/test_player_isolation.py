"""Player isolation, answer-key firewall, miss-limit, and crossing-reveal tests (PIT-005)."""

from __future__ import annotations

from src.agents import CreatorAgent, FixedPlayerAgent, load_personas
from src.config import CONFIG_DIR
from src.evaluation import build_persona_news_view, build_public_puzzle
from src.learning import load_creator_state
from src.llm import MockLLMClient
from tests.fixtures import make_mock_llm_handler, make_test_corpus


def test_persona_news_view_strict_body_firewall() -> None:
    corpus = make_test_corpus("2026-12-23")
    personas = {p.persona_id: p for p in load_personas()}

    sports_view = build_persona_news_view(corpus, personas["sports_fan"])
    for item in sports_view.items:
        if item.topic == "sports":
            assert item.body_text is not None and len(item.body_text) > 10
        else:
            assert item.body_text is None, f"LEAK: sports_fan saw body for {item.topic}"

    ent_view = build_persona_news_view(corpus, personas["entertainment_fan"])
    assert all(i.body_text is None for i in ent_view.items if i.topic != "entertainment")

    ca_view = build_persona_news_view(corpus, personas["current_affairs_fan"])
    assert all(i.body_text is None for i in ca_view.items if i.topic != "current_affairs")


def test_public_puzzle_contains_zero_unrevealed_answers() -> None:
    llm = MockLLMClient(make_mock_llm_handler())
    corpus = make_test_corpus("2026-12-23")
    state = load_creator_state(CONFIG_DIR / "creator_state_v0.json")
    priv = CreatorAgent(llm).create_puzzle(puzzle_id="iso-1", corpus=corpus, state=state)

    pub_empty = build_public_puzzle(priv, solved_word_ids=set())
    dumped = pub_empty.model_dump_json()
    for row in pub_empty.empty_grid_mask:
        assert all(ch in "#_" for ch in row)
    for w in priv.words:
        assert f'"{w.answer}"' not in dumped

    # Solving one word reveals ONLY that word's letters (and shared crossing cells)
    first_id = priv.words[0].id
    pub_one = build_public_puzzle(priv, solved_word_ids={first_id})
    clue_one = next(c for c in pub_one.clues if c.id == first_id)
    assert "_" not in clue_one.pattern_mask
    assert clue_one.revealed_crossings == len(priv.words[0].answer)


def test_player_prompt_payload_has_no_answers_and_strict_limits() -> None:
    llm = MockLLMClient(make_mock_llm_handler(), record_calls=True)
    corpus = make_test_corpus("2026-12-23")
    state = load_creator_state(CONFIG_DIR / "creator_state_v0.json")
    priv = CreatorAgent(llm).create_puzzle(puzzle_id="iso-2", corpus=corpus, state=state)

    # Clear creator calls so we inspect ONLY player payloads
    llm.last_calls.clear()
    player = FixedPlayerAgent(llm)
    fp_before = player.fingerprint
    plays = player.play_all_personas(priv, corpus)
    assert player.fingerprint == fp_before

    # Inspect every serialized player prompt for zero answer leakage from body of unauthorized topics
    sports_calls = [c for c in llm.last_calls if c["purpose"] == "player_sports_fan"]
    assert len(sports_calls) > 0
    for call in sports_calls:
        # Entertainment article full body text MUST never appear inside sports_fan prompt
        ent_art = next(a for a in corpus.articles if a.topic == "entertainment")
        assert ent_art.body_text not in call["user_prompt"]
        assert "HEADLINE ONLY" in call["user_prompt"]

    # Check exact miss-limit termination & gave_up consistency
    limits = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}
    for pl in plays:
        streak = 0
        for a in pl.attempts:
            assert streak < limits[pl.persona], f"{pl.persona} continued past miss limit!"
            streak = 0 if a.is_correct else streak + 1
        assert pl.gave_up == (streak >= limits[pl.persona])
        assert pl.streak_at_end == streak


def test_player_streak_resets_after_n_minus_1_misses() -> None:
    """sports_fan (limit=3): miss, miss, HIT (resets to 0), miss, miss -> does NOT give up!"""
    corpus = make_test_corpus("2026-12-23")
    state = load_creator_state(CONFIG_DIR / "creator_state_v0.json")
    priv = CreatorAgent(MockLLMClient(make_mock_llm_handler())).create_puzzle(
        puzzle_id="stk-1", corpus=corpus, state=state, refine_clues=False
    )
    clue_to_ans = {w.clue: w.answer for w in priv.words}
    seq_idx = {"n": 0}

    def scripted_handler(purpose: str, _sys: str, user_prompt: str, _model) -> dict:
        if not purpose.startswith("player_"):
            return make_mock_llm_handler()(purpose, _sys, user_prompt, _model)
        i = seq_idx["n"]
        seq_idx["n"] += 1
        # Pattern: miss, miss, HIT, miss, miss, HIT, miss, HIT -> streak never hits 3!
        if i in (2, 5, 7):
            import re

            m = re.search(r"- Clue: (.+)", user_prompt)
            return {"guess": clue_to_ans.get(m.group(1).strip(), "") if m else ""}
        return {"guess": ""}

    llm = MockLLMClient(scripted_handler)
    player = FixedPlayerAgent(llm)
    sports = next(p for p in player.personas if p.persona_id == "sports_fan")
    res = player.play_persona(persona=sports, private_puzzle=priv, corpus=corpus)
    assert len(res.attempts) == 8
    assert res.words_solved == 3
    assert res.gave_up is False
    assert res.streak_at_end == 0


def test_player_zero_memory_across_two_sequential_puzzles() -> None:
    """Playing puzzle 1 MUST leave zero trace inside prompts for puzzle 2."""
    llm = MockLLMClient(make_mock_llm_handler(), record_calls=True)
    state = load_creator_state(CONFIG_DIR / "creator_state_v0.json")
    c1 = make_test_corpus("2026-12-23")
    c2 = make_test_corpus("2026-12-24")
    p1 = CreatorAgent(llm).create_puzzle(puzzle_id="mem-FIRST-999", corpus=c1, state=state, refine_clues=False)
    p2 = CreatorAgent(llm).create_puzzle(puzzle_id="mem-SECOND-888", corpus=c2, state=state, refine_clues=False)

    player = FixedPlayerAgent(llm)
    sports = next(p for p in player.personas if p.persona_id == "sports_fan")
    player.play_persona(persona=sports, private_puzzle=p1, corpus=c1)
    llm.last_calls.clear()
    player.play_persona(persona=sports, private_puzzle=p2, corpus=c2)
    assert len(llm.last_calls) > 0
    for call in llm.last_calls:
        assert "mem-FIRST-999" not in call["user_prompt"]
        assert "2026-12-23" not in call["user_prompt"]

