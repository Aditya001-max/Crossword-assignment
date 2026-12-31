"""Reusable offline test fixtures (STRICTLY for pytest — never used as submission data)."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel

from src.schemas import NewsArticle, NewsCorpus, NewsEvidence, Topic, WordCandidate

# Realistic 28-word synthetic test vocabulary with guaranteed evidence quotes
TEST_VOCAB: list[tuple[str, Topic, str, str, str]] = [
    ("WICKET", "sports", "Last-ball wicket seals thriller", "A stunning last-ball wicket sealed the dramatic one-run cricket win.", "Final delivery dismissed the batter"),
    ("STRIKER", "sports", "Young striker nets debut hat-trick", "The teenage striker scored three goals in the opening half.", "Forward who scored three goals"),
    ("DERBY", "sports", "Rivals clash in tense derby", "Fans packed the stadium for the fierce city derby match.", "Local clash between city rivals"),
    ("CAPTAIN", "sports", "Team captain lifts cup", "The veteran captain praised her squad after lifting the trophy.", "On-field leader who gave speech"),
    ("TROPHY", "sports", "Club secures historic trophy", "Supporters celebrated long after the shiny trophy was awarded.", "Silverware won in the final"),
    ("MEDAL", "sports", "Sprinter claims first medal", "She broke her personal best to claim a bronze medal.", "Podium prize for the sprinter"),
    ("PENALTY", "sports", "Late penalty decides semi-final", "The referee awarded a stoppage-time penalty inside the box.", "Spot kick awarded late on"),
    ("TRAILER", "entertainment", "Space epic trailer sets record", "Viewers watched the two-minute trailer millions of times online.", "Short preview for upcoming film"),
    ("ALBUM", "entertainment", "Band drops surprise album", "The indie quartet released an eleven-track album at midnight.", "Surprise midnight record release"),
    ("ACTOR", "entertainment", "Lead actor tries directing", "The award-winning actor confirmed his first feature behind the camera.", "Screen star now helming a film"),
    ("SINGER", "entertainment", "Pop singer extends world tour", "Demand prompted the chart-topping singer to add five stadium dates.", "Vocalist adding extra tour stops"),
    ("SEQUEL", "entertainment", "Animated sequel tops box office", "Families flocked to cinemas for the long-awaited sequel premiere.", "Follow-up installment earning millions"),
    ("CONCERT", "entertainment", "Charity concert raises funds", "Thousands attended the outdoor benefit concert despite light rain.", "Live music show for charity"),
    ("DRAMA", "entertainment", "Period drama sweeps awards", "Critics hailed the four-part historical drama for sharp writing.", "Serious television story praised"),
    ("BUDGET", "current_affairs", "City unveils annual budget", "Lawmakers approved a new budget boosting public transit spending.", "Yearly spending plan passed today"),
    ("MERGER", "current_affairs", "Airlines agree major merger", "Regulators will review the proposed merger of two regional carriers.", "Corporate deal joining two firms"),
    ("TARIFF", "current_affairs", "New trade tariff takes effect", "Importers prepared for a fresh tariff on imported steel.", "Border tax on foreign goods"),
    ("SUMMIT", "current_affairs", "Leaders gather for summit", "Delegates arrived early for the two-day global climate summit.", "High-level diplomatic meeting"),
    ("SENATE", "current_affairs", "Upper senate debates bill", "Members of the senate debated the privacy amendment until dusk.", "Legislative chamber weighing bill"),
    ("MARKET", "current_affairs", "Bond market rallies sharply", "Investors cheered lower inflation as the bond market surged.", "Trading arena reacting to news"),
    ("TREATY", "current_affairs", "Nations sign ocean treaty", "Twelve coastal states ratified the new maritime treaty agreement.", "Formal pact signed by nations"),
    ("ENERGY", "other", "Clean energy output climbs", "Grid operators reported record solar energy output this week.", "Power generated from sunlight"),
    ("CLIMATE", "other", "Report tracks climate shifts", "Researchers published new climate measurements from polar buoys.", "Long-term weather pattern data"),
    ("LAUNCH", "other", "Rocket launch clears pad", "Engineers cheered as the morning rocket launch proceeded smoothly.", "Spacecraft liftoff this morning"),
    ("ORBIT", "other", "Probe enters lunar orbit", "Telemetry confirmed the spacecraft settled into stable orbit.", "Curved path around the moon"),
    ("SOLAR", "other", "Town opens solar farm", "Batteries paired with the solar panels cut evening emissions.", "Sun-powered electricity array"),
    ("BRIDGE", "other", "New steel bridge reopens", "Commuters crossed the repaired river bridge ahead of schedule.", "Span reopened over the river"),
    ("OCEAN", "other", "Survey maps deep ocean trench", "Sensors aboard the vessel charted an unexplored ocean ridge.", "Vast sea floor region studied"),
]


def make_test_corpus(news_date: str = "2026-12-23") -> NewsCorpus:
    articles = [
        NewsArticle(
            article_id=f"art-{i + 1:03d}",
            topic=topic,
            title=title,
            url=f"https://example.test/news/{news_date}/{ans.lower()}",
            published_date=news_date,
            section=topic,
            body_text=body,
            source_provider="test_fixture",
        )
        for i, (ans, topic, title, body, _clue) in enumerate(TEST_VOCAB)
    ]
    return NewsCorpus(
        news_date=news_date,
        fetched_at="2026-12-31T00:00:00Z",
        timezone_convention="UTC",
        source_provider="test_fixture",
        sha256="fixture-sha",
        articles=articles,
    )


def make_test_candidates(corpus: NewsCorpus) -> list[WordCandidate]:
    vocab_by_ans = {ans: (clue, body) for ans, _t, _ti, body, clue in TEST_VOCAB}
    out: list[WordCandidate] = []
    for i, art in enumerate(corpus.articles):
        ans = TEST_VOCAB[i][0]
        clue, quote = vocab_by_ans[ans]
        out.append(
            WordCandidate(
                answer=ans,
                topic=art.topic,
                evidence=NewsEvidence(
                    article_id=art.article_id,
                    title=art.title,
                    url=art.url,
                    published_date=art.published_date,
                    evidence_quote=quote,
                    headline_contains_answer=(ans.lower() in art.title.lower()),
                ),
                clue_draft=clue,
                headline_visible=(ans.lower() in art.title.lower()),
                familiarity_est=0.75 if i % 2 == 0 else 0.45,
                difficulty_est=0.35 if i % 3 == 0 else (0.55 if i % 3 == 1 else 0.75),
                composite_score=1.0 - (i % 5) * 0.05,
            )
        )
    return out


def make_mock_llm_handler() -> Any:
    """Deterministic handler covering creator extraction, clue refinement, player guessing, and reflection."""
    clue_to_answer = {clue: ans for ans, _t, _ti, _b, clue in TEST_VOCAB}

    def handler(purpose: str, system_prompt: str, user_prompt: str, response_model: type[BaseModel]) -> dict[str, Any]:
        if purpose == "creator_extract_candidates":
            # Parse article IDs present in prompt
            items = []
            for i, (ans, _t, _ti, body, clue) in enumerate(TEST_VOCAB):
                aid = f"art-{i + 1:03d}"
                if f"[{aid}]" in user_prompt:
                    items.append(
                        {
                            "answer": ans,
                            "article_id": aid,
                            "evidence_quote": body,
                            "clue_draft": clue,
                            "familiarity_est": 0.75 if i % 2 == 0 else 0.5,
                            "difficulty_est": 0.4 if i % 3 == 0 else (0.55 if i % 3 == 1 else 0.7),
                        }
                    )
            return {"candidates": items}

        if purpose == "creator_refine_clues":
            return {"revisions": []}  # Keep validated drafts unchanged

        if purpose.startswith("player_"):
            # Extract clue line & answer via clue text (NOTE: mock simulates a reader knowing ~5-6 clues!)
            m_clue = re.search(r"- Clue: (.+)", user_prompt)
            m_len = re.search(r"- Length: (\d+) letters", user_prompt)
            m_topic = re.search(r"- Topic: (\w+)", user_prompt)
            clue_txt = m_clue.group(1).strip() if m_clue else ""
            expected_len = int(m_len.group(1)) if m_len else 0
            topic = m_topic.group(1) if m_topic else "other"
            ans = clue_to_answer.get(clue_txt, "")
            # Simulate realistic imperfect reader: always knows own topic + first few headline clues, misses rare ones
            if purpose == "player_sports_fan" and topic in ("sports", "entertainment", "other"):
                return {"guess": ans if len(ans) == expected_len else ""}
            if purpose == "player_entertainment_fan" and topic in ("entertainment", "sports"):
                return {"guess": ans if len(ans) == expected_len else ""}
            if purpose == "player_current_affairs_fan" and topic in ("current_affairs", "other"):
                return {"guess": ans if len(ans) == expected_len else ""}
            return {"guess": ""}

        if purpose == "creator_reflect":
            # Parse total_loss from prompt JSON and nudge gently toward [5, 6]
            m_loss = re.search(r'"total_loss":\s*(\d+)', user_prompt)
            loss = int(m_loss.group(1)) if m_loss else 0
            return {
                "evidence_summary": f"Observed total_loss={loss}; adjusting difficulty and headline clarity cautiously.",
                "failure_patterns": ["Attempted misses concentrated on non-preferred topics without crossings."],
                "difficulty_delta": -0.05 if loss > 0 else 0.0,
                "headline_ratio_delta": 0.05 if loss > 0 else 0.0,
                "familiarity_delta": 0.04 if loss > 0 else 0.0,
                "topic_quota_shift": {"sports": 1, "other": -1} if loss >= 4 else {},
                "add_clue_rules": ["Include a clear news-context anchor for non-headline words."] if loss > 0 else [],
                "remove_clue_rules": [],
                "add_avoid_patterns": ["Overly broad single-noun clues"],
                "expected_effect": "Move under-solving personas closer to 5-6 solved words.",
                "uncertainty_note": "Single day sample; news difficulty varies across dates.",
            }

        raise ValueError(f"Unexpected mock LLM purpose: {purpose} ({json.dumps(response_model.model_name if hasattr(response_model,'model_name') else response_model.__name__)})")

    return handler
