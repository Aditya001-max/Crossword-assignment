"""News collection, sanitization, date verification, and caching package."""

from src.news.guardian import (
    GuardianNewsClient,
    load_corpus,
    save_corpus,
    verify_corpus_dates,
)
from src.news.sanitizer import sanitize_text, wrap_untrusted_news

__all__ = [
    "GuardianNewsClient",
    "load_corpus",
    "sanitize_text",
    "save_corpus",
    "verify_corpus_dates",
    "wrap_untrusted_news",
]
