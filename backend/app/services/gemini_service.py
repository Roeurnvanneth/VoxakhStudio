"""Backward-compatible alias module re-exporting translation_service symbols."""

from app.services.translation_service import (
    DEFAULT_GEMINI_MODEL,
    _parse_translation_response,
    resolve_gemini_model,
    translate_subtitles_to_khmer,
)

__all__ = [
    "DEFAULT_GEMINI_MODEL",
    "_parse_translation_response",
    "resolve_gemini_model",
    "translate_subtitles_to_khmer",
]
