"""The Guardian Open Platform API collector, date verifier, deduplicator, and disk cache."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import httpx

from src.config import DATA_NEWS_DIR, redact_secret
from src.news.sanitizer import sanitize_text
from src.schemas import NewsArticle, NewsCorpus, Topic

GUARDIAN_SEARCH_URL = "https://content.guardianapis.com/search"

# Verified editorial section mapping matching assignment persona topics
TOPIC_SECTIONS: dict[Topic, str] = {
    "sports": "sport|football",
    "entertainment": "film|music|culture|stage|tv-and-radio",
    "current_affairs": "politics|business|technology|world",
    "other": "science|environment|travel|lifeandstyle|books",
}

TOPIC_FALLBACK_SECTIONS: dict[Topic, str] = {
    "entertainment": "artanddesign|games|books|media|fashion",
    "current_affairs": "uk-news|us-news|money|society",
}


class NewsProvider(Protocol):
    def fetch_day(self, news_date: str, per_topic: int = 8) -> NewsCorpus: ...


def map_guardian_section_to_topic(section_id: str, requested_topic: Topic) -> Topic:
    s = section_id.lower()
    if s in {"sport", "football"}:
        return "sports"
    if s in {"film", "music", "culture", "stage", "tv-and-radio", "games", "artanddesign"}:
        return "entertainment"
    if s in {"politics", "business", "technology", "money", "us-news", "uk-news", "world"}:
        return "current_affairs"
    return requested_topic


def _compute_corpus_sha256(articles: list[NewsArticle]) -> str:
    payload = json.dumps([a.model_dump() for a in articles], sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def verify_corpus_dates(corpus: NewsCorpus) -> list[str]:
    """Return errors for any article whose published_date != corpus.news_date."""
    errs: list[str] = []
    for a in corpus.articles:
        if a.published_date != corpus.news_date:
            errs.append(f"{a.article_id}: published_date {a.published_date} != {corpus.news_date}")
    return errs


def save_corpus(corpus: NewsCorpus, cache_dir: Path = DATA_NEWS_DIR) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    corpus.sha256 = _compute_corpus_sha256(corpus.articles)
    out_path = cache_dir / f"{corpus.news_date}.json"
    tmp_path = cache_dir / f"{corpus.news_date}.json.tmp"
    tmp_path.write_text(corpus.model_dump_json(indent=2), encoding="utf-8")
    tmp_path.replace(out_path)
    return out_path


def load_corpus(news_date: str, cache_dir: Path = DATA_NEWS_DIR) -> NewsCorpus | None:
    path = cache_dir / f"{news_date}.json"
    if not path.exists():
        return None
    corpus = NewsCorpus.model_validate_json(path.read_text(encoding="utf-8"))
    errs = verify_corpus_dates(corpus)
    if errs:
        raise ValueError(f"Cached corpus {path} failed date verification: {errs}")
    return corpus


class GuardianNewsClient:
    """Official Guardian Open Platform Content API client (free non-commercial dev key).

    Respects 1 req/sec rate throttle, uses use-date=published (UTC webPublicationDate),
    and strictly discards any article whose UTC publication date != requested news_date.
    """

    def __init__(
        self,
        api_key: str,
        timeout_s: float = 30.0,
        min_interval_s: float = 1.05,
        cache_dir: Path = DATA_NEWS_DIR,
    ) -> None:
        if not api_key:
            raise ValueError(
                "GUARDIAN_API_KEY is missing. Register free at "
                "https://open-platform.theguardian.com/access/ and set it in .env."
            )
        self._api_key = api_key
        self._timeout = timeout_s
        self._min_interval_s = min_interval_s
        self._cache_dir = cache_dir
        self._last_req_ts = 0.0

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_req_ts
        if elapsed < self._min_interval_s:
            time.sleep(self._min_interval_s - elapsed)
        self._last_req_ts = time.monotonic()

    def _request_section(
        self, client: httpx.Client, news_date: str, sections: str, page_size: int
    ) -> list[dict]:
        params = {
            "section": sections,
            "from-date": news_date,
            "to-date": news_date,
            "use-date": "published",  # strict original publication date, NOT last-modified!
            "page-size": min(page_size, 50),
            "order-by": "newest",
            "show-fields": "headline,standfirst,bodyText",
        }
        headers = {"api-key": self._api_key}
        last_err: str = "unknown"
        for backoff in (0.0, 2.0, 5.0, 10.0):
            if backoff:
                time.sleep(backoff)
            self._throttle()
            try:
                resp = client.get(GUARDIAN_SEARCH_URL, params=params, headers=headers)
            except httpx.TransportError as exc:
                last_err = str(exc)[:120]
                continue
            if resp.status_code in (429, 500, 502, 503, 504):
                last_err = f"HTTP {resp.status_code}"
                continue
            if resp.status_code >= 400:
                raise RuntimeError(
                    f"Guardian API HTTP {resp.status_code} for {news_date} ({sections}): "
                    f"{redact_secret(resp.text[:250], self._api_key)}"
                )
            return resp.json().get("response", {}).get("results", [])
        raise RuntimeError(f"Guardian API retries exhausted for {news_date} ({sections}): {last_err}")

    def fetch_day(
        self, news_date: str, per_topic: int = 8, force_refresh: bool = False
    ) -> NewsCorpus:
        if not force_refresh:
            cached = load_corpus(news_date, self._cache_dir)
            if cached is not None:
                return cached

        seen_urls: set[str] = set()
        seen_titles: set[str] = set()
        articles: list[NewsArticle] = []

        with httpx.Client(timeout=self._timeout) as client:
            for topic, sections in TOPIC_SECTIONS.items():
                results = self._request_section(client, news_date, sections, page_size=per_topic * 2)
                topic_added = 0
                for item in results:
                    if topic_added >= per_topic:
                        break
                    pub_raw = str(item.get("webPublicationDate", ""))
                    pub_date = pub_raw[:10]
                    if pub_date != news_date:
                        continue  # strict UTC publication-date gate
                    url = str(item.get("webUrl", "")).strip()
                    if not url.startswith("http") or url in seen_urls:
                        continue
                    fields = item.get("fields", {}) or {}
                    title = sanitize_text(str(fields.get("headline") or item.get("webTitle", "")), max_chars=240)
                    title_key = title.lower()
                    if not title or title_key in seen_titles:
                        continue
                    raw_body = str(fields.get("bodyText") or fields.get("standfirst") or "")
                    body = sanitize_text(raw_body, max_chars=1600)
                    if len(body) < 80:
                        continue  # skip thin/live-blog stubs with no readable content
                    section_id = str(item.get("sectionId", ""))
                    mapped_topic = map_guardian_section_to_topic(section_id, topic)
                    seen_urls.add(url)
                    seen_titles.add(title_key)
                    articles.append(
                        NewsArticle(
                            article_id=f"art-{len(articles) + 1:03d}",
                            topic=mapped_topic,
                            title=title,
                            url=url,
                            published_date=pub_date,
                            section=section_id,
                            body_text=body,
                            source_provider="guardian_api",
                        )
                    )
                    topic_added += 1

        if not articles:
            raise RuntimeError(f"No verified Guardian articles found for {news_date}.")

        # Fallback section check strictly for same UTC date if a required persona topic came up empty
        present = {a.topic for a in articles}
        missing = {"sports", "entertainment", "current_affairs"} - present
        if missing:
            with httpx.Client(timeout=self._timeout) as client:
                for mtopic in sorted(missing):
                    fb_sec = TOPIC_FALLBACK_SECTIONS.get(mtopic)  # type: ignore[arg-type]
                    if not fb_sec:
                        continue
                    for item in self._request_section(client, news_date, fb_sec, page_size=per_topic * 2):
                        pub_date = str(item.get("webPublicationDate", ""))[:10]
                        if pub_date != news_date:
                            continue
                        url = str(item.get("webUrl", "")).strip()
                        if not url.startswith("http") or url in seen_urls:
                            continue
                        fields = item.get("fields", {}) or {}
                        title = sanitize_text(str(fields.get("headline") or item.get("webTitle", "")), max_chars=240)
                        if not title or title.lower() in seen_titles:
                            continue
                        body = sanitize_text(str(fields.get("bodyText") or fields.get("standfirst") or ""), max_chars=1600)
                        if len(body) < 80:
                            continue
                        seen_urls.add(url)
                        seen_titles.add(title.lower())
                        articles.append(
                            NewsArticle(
                                article_id=f"art-{len(articles) + 1:03d}",
                                topic=mtopic,  # type: ignore[arg-type]
                                title=title,
                                url=url,
                                published_date=pub_date,
                                section=str(item.get("sectionId", "")),
                                body_text=body,
                                source_provider="guardian_api",
                            )
                        )
                        if sum(1 for a in articles if a.topic == mtopic) >= 3:
                            break
            present = {a.topic for a in articles}
            missing = {"sports", "entertainment", "current_affairs"} - present
        if missing:
            counts = {t: sum(1 for a in articles if a.topic == t) for t in ("sports", "entertainment", "current_affairs", "other")}
            raise RuntimeError(
                f"Guardian corpus for {news_date} missing required persona topics: {sorted(missing)} (counts={counts})"
            )

        corpus = NewsCorpus(
            news_date=news_date,
            fetched_at=datetime.now(UTC).isoformat(),
            timezone_convention="UTC",
            source_provider="guardian_api",
            articles=articles,
        )
        save_corpus(corpus, self._cache_dir)
        return corpus
