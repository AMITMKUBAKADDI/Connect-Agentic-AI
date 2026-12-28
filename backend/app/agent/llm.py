"""Gemini LLM factory for Phase 2 (honest 503 if GEMINI_API_KEY is not configured)."""

from __future__ import annotations

from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError


def get_gemini_chat_model(settings: Settings) -> ChatGoogleGenerativeAI:
    if not settings.gemini_api_key or settings.gemini_api_key.startswith("replace-with-"):
        raise ServiceUnavailableError(
            "GEMINI_API_KEY is not configured in backend/.env. Add a Google AI Studio free-tier key to enable live AI chat.",
            code="GEMINI_NOT_CONFIGURED",
        )
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
        temperature=0.0,
    )
