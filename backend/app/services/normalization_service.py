"""Text normalization utilities for student names and college names."""

import re
import unicodedata

_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]")
_MULTI_SPACE_RE = re.compile(r"\s+")


def normalize_text(raw: str | None) -> str:
    """NFKC-normalize, lowercase, replace '&' with 'and', strip punctuation & collapse spaces."""
    if not raw:
        return ""
    value = unicodedata.normalize("NFKC", raw).lower()
    value = value.replace("&", " and ")
    value = _NON_ALNUM_RE.sub(" ", value)
    return _MULTI_SPACE_RE.sub(" ", value).strip()


def normalize_college_name(raw: str | None) -> str:
    """Normalize a college name while preserving original string separately in DB."""
    return normalize_text(raw)


def normalize_student_name(raw: str | None) -> str:
    """Normalize a student name for duplicate grouping and matching comparisons."""
    return normalize_text(raw)
