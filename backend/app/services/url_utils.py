"""Canonical LinkedIn URL normalization helper (zero scraping)."""

from __future__ import annotations

import re

_LINKEDIN_SLUG_RE = re.compile(r"linkedin\.com/in/([A-Za-z0-9._%-]+)", re.IGNORECASE)


def canonicalize_linkedin_url(url: str | None) -> str | None:
    """Normalize LinkedIn profile URLs to https://linkedin.com/in/<slug> for deduplication."""
    if not url:
        return None
    cleaned = url.strip()
    match = _LINKEDIN_SLUG_RE.search(cleaned)
    if match:
        slug = match.group(1).strip("/").lower()
        return f"https://linkedin.com/in/{slug}"
    return cleaned.rstrip("/").lower()
