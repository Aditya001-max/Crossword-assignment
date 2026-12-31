"""HTML/text sanitization and prompt-injection wrapping for untrusted news data."""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
WHITESPACE_RE = re.compile(r"\s+")
TAG_ESCAPE_RE = re.compile(r"</?\s*untrusted_news_data\s*>", flags=re.IGNORECASE)


def sanitize_text(raw: str, max_chars: int = 1600) -> str:
    """Strip HTML tags, remove control chars, neutralize boundary tags, and cap length."""
    if not raw:
        return ""
    if "<" in raw and ">" in raw:
        text = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
    else:
        text = raw
    text = CONTROL_CHARS_RE.sub("", text)
    text = TAG_ESCAPE_RE.sub("[tag-removed]", text)
    text = WHITESPACE_RE.sub(" ", text).strip()
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0] + "..."
    return text


def wrap_untrusted_news(label: str, text: str) -> str:
    """Wrap external news text in explicit delimiter tags to mitigate prompt injection."""
    safe = sanitize_text(text)
    return f'<untrusted_news_data source="{label}">\n{safe}\n</untrusted_news_data>'
