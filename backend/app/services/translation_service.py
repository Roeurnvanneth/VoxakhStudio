"""Khmer subtitle translation service: Gemini primary + automatic free GoogleTranslator fallback."""

from concurrent.futures import ThreadPoolExecutor
import json
import logging
import re
import time
from typing import Any, Optional

from deep_translator import GoogleTranslator
from google import genai
from google.genai import types
from pydantic import BaseModel
import requests

from app.config import settings
from app.models import SubtitleLine
from app.services.srt_utils import ms_to_srt


logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"


class _TranslatedItem(BaseModel):
    id: int
    khmer_text: str
    gender: str = "male"  # "male" or "female"
    speaker_gender: Optional[str] = None


class _TranslationBatchOutput(BaseModel):
    translations: list[_TranslatedItem]


class _RecapSegment(BaseModel):
    id: int
    start_ms: int
    end_ms: int
    original_summary: str = ""
    khmer_text: str
    gender: str = "male"


class _RecapOutput(BaseModel):
    segments: list[_RecapSegment]


class _ViralMetaOutput(BaseModel):
    hooks: list[str]
    caption: str
    hashtags: list[str]


VIRAL_SYSTEM_INSTRUCTION = """You are a Cambodian social media viral growth strategist for TikTok, Facebook Reels, and YouTube Shorts drama channels.
Given a drama script, generate:
1. `hooks`: 3 short, high-curiosity, emotionally punchy Khmer viral hook titles (under 12 words each).
2. `caption`: 1 engaging Khmer post caption encouraging comments and shares.
3. `hashtags`: 6-10 relevant Khmer and English drama hashtags (each starting with `#`).
Return strictly valid JSON matching {"hooks": ["...","...","..."], "caption": "...", "hashtags": ["#..."]}. No markdown, no commentary."""


SYSTEM_INSTRUCTION = """You are an expert Cambodian drama dubbing translator and script adapter.
Translate Chinese or English drama subtitles into SHORT, natural, emotionally expressive spoken Khmer dialogue for AI voiceover dubbing.

Guidelines:
1. Write concise, punchy conversational Cambodian drama dialogue matching the original line's brevity and length—NEVER produce long, formal, or word-for-word literal translations.
2. Trim redundant words and stiff clauses so each Khmer line can be spoken calmly and clearly within its `duration_sec` window without needing fast playback.
3. Use natural Khmer pronouns and honorifics fitted to the scene (e.g., បង/អូន, លោក/អ្នកនាង, ឯង/ខ្ញុំ, ព្រះអង្គ/ម្ចាស់ក្សត្រី for historical dramas).
4. Infer the speaker's `gender` ("male" or "female") for EVERY line from dialogue context, pronouns, address terms, and scene continuity across consecutive lines.
5. Return strictly valid JSON matching {"translations": [{"id": <int>, "khmer_text": "<string>", "gender": "male"|"female"}]}. No markdown, no commentary."""


RECAP_SYSTEM_INSTRUCTION = """You are an expert Cambodian TikTok/Reels movie recap storyteller.
Given timed drama subtitles, write an exciting, hook-driven Khmer narration recap script split into well-paced timed segments.

Guidelines:
1. Start segment 1 with an intriguing hook that grabs viewers in the first 3 seconds.
2. Summarize the plot clearly in dramatic, natural spoken Khmer suitable for voiceover narration (avoid dry literal line-by-line translation).
3. Keep each segment concise enough to be spoken comfortably within its `[start_ms, end_ms]` window at a calm pace.
4. Return strictly valid JSON matching {"segments": [{"id": <int>, "start_ms": <int>, "end_ms": <int>, "original_summary": "<short source note>", "khmer_text": "<spoken Khmer recap>", "gender": "male"|"female"}]}. No markdown, no commentary."""


def resolve_gemini_model(model_name: Optional[str]) -> str:
    """Resolve the Gemini model name and migrate deprecated gemini-2.5-* models."""
    raw = (model_name or settings.gemini_model or DEFAULT_GEMINI_MODEL).strip()
    if not raw:
        return DEFAULT_GEMINI_MODEL

    normalized = raw.lower()
    if normalized.startswith("models/"):
        normalized = normalized[len("models/") :]
        raw = raw[len("models/") :]

    if normalized.startswith("gemini-2.5"):
        logger.info(
            "Migrating deprecated Gemini model '%s' -> '%s'",
            raw,
            DEFAULT_GEMINI_MODEL,
        )
        return DEFAULT_GEMINI_MODEL

    return raw


def _map_voice(gender: str, current_voice: str) -> str:
    normalized = (gender or "").strip().lower()
    if normalized == "female":
        return "km-KH-SreymomNeural"
    if normalized == "male":
        return "km-KH-PisethNeural"
    return current_voice or "km-KH-PisethNeural"


def _strip_code_fences(raw: str) -> str:
    text = raw.strip()
    fence_match = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", text, re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return text


def _extract_json_value(text: str) -> Any:
    """Parse JSON from raw response text, tolerating surrounding prose or code fences."""
    cleaned = _strip_code_fences(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()
    for idx, ch in enumerate(cleaned):
        if ch in ("{", "["):
            try:
                obj, _ = decoder.raw_decode(cleaned[idx:])
                return obj
            except json.JSONDecodeError:
                continue

    raise ValueError("Response did not contain valid JSON.")


def _normalize_parsed_items(data: Any) -> list[_TranslatedItem]:
    """Normalize dict/list JSON structures into a list of _TranslatedItem."""
    if isinstance(data, dict):
        raw_items = (
            data.get("translations")
            or data.get("items")
            or data.get("lines")
            or data.get("results")
        )
        if raw_items is None and "id" in data:
            raw_items = [data]
    elif isinstance(data, list):
        raw_items = data
    else:
        raw_items = None

    if not isinstance(raw_items, list):
        raise ValueError("JSON response is missing a 'translations' array.")

    items: list[_TranslatedItem] = []
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        raw_id = entry.get("id")
        if raw_id is None:
            continue
        try:
            line_id = int(str(raw_id).strip())
        except (TypeError, ValueError):
            continue

        khmer_text = str(
            entry.get("khmer_text")
            or entry.get("khmer")
            or entry.get("translation")
            or entry.get("text")
            or ""
        ).strip()
        gender = str(
            entry.get("gender") or entry.get("speaker_gender") or "unknown"
        ).strip().lower()
        if gender not in ("male", "female", "unknown"):
            gender = "unknown"

        items.append(
            _TranslatedItem(
                id=line_id,
                khmer_text=khmer_text,
                gender=gender,
                speaker_gender=gender,
            )
        )

    if not items:
        raise ValueError("Parsed translation JSON contained zero valid subtitle items.")
    return items


def _parse_translation_response(raw_text: str) -> list[_TranslatedItem]:
    """Parse Gemini JSON response with strict schema first, then tolerant fallback parsing."""
    if not raw_text or not raw_text.strip():
        raise ValueError("Gemini returned an empty translation response.")

    try:
        parsed = _TranslationBatchOutput.model_validate_json(raw_text.strip())
        if parsed.translations:
            return parsed.translations
    except Exception:
        pass

    extracted = _extract_json_value(raw_text)
    return _normalize_parsed_items(extracted)


def _is_non_retryable_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(
        token in msg
        for token in (
            "API_KEY_INVALID",
            "API KEY NOT VALID",
            "PERMISSION_DENIED",
            "UNAUTHENTICATED",
            "401",
            "403",
            "404",
            "NOT_FOUND",
            "429",
            "RESOURCE_EXHAUSTED",
            "QUOTA",
        )
    )


def _classify_gemini_fallback_reason(exc: Exception) -> str:
    """Return a concise human-readable reason when Gemini triggers fallback."""
    msg = str(exc).upper()
    if "503" in msg or "UNAVAILABLE" in msg or "OVERLOADED" in msg:
        return "Gemini busy (503)"
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "QUOTA" in msg or "RATE" in msg:
        return "Gemini rate limit (429)"
    if "404" in msg or "NOT_FOUND" in msg:
        return "Gemini model unavailable (404)"
    if any(k in msg for k in ("API_KEY_INVALID", "API KEY NOT VALID", "401", "403", "PERMISSION_DENIED")):
        return "Gemini API key invalid"
    return "Gemini unavailable"


def _translate_single_batch(
    client: genai.Client,
    model_name: str,
    payload: dict[str, Any],
) -> list[_TranslatedItem]:
    """Call Gemini for one batch with 2 quick retries on 503/transient errors."""
    prompt = (
        "Translate the following `lines_to_translate` into natural spoken Khmer "
        "and infer `speaker_gender` ('male', 'female', or 'unknown') for each line:\n"
        + json.dumps(payload, ensure_ascii=False)
    )

    last_exc: Optional[Exception] = None
    max_attempts = 3  # 1 initial call + 2 quick retries

    for attempt in range(1, max_attempts + 1):
        use_schema = attempt < max_attempts
        try:
            config_kwargs: dict[str, Any] = {
                "system_instruction": SYSTEM_INSTRUCTION,
                "response_mime_type": "application/json",
                "temperature": 0.35,
            }
            if use_schema:
                config_kwargs["response_schema"] = _TranslationBatchOutput

            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            )
            raw_text = (getattr(response, "text", None) or "").strip()
            return _parse_translation_response(raw_text)
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "Gemini translation batch attempt %d/%d failed (%s): %s",
                attempt,
                max_attempts,
                type(exc).__name__,
                exc,
            )
            if _is_non_retryable_error(exc) or attempt >= max_attempts:
                break
            time.sleep(0.6 * attempt)

    raise RuntimeError(f"{last_exc}") from last_exc


def _translate_text_via_gtx(text: str) -> str:
    """Secondary Google Translate JSON endpoint if deep-translator web scraping hits 429."""
    resp = requests.get(
        "https://translate.googleapis.com/translate_a/single",
        params={
            "client": "gtx",
            "sl": "auto",
            "tl": "km",
            "dt": "t",
            "q": text,
        },
        timeout=12,
    )
    resp.raise_for_status()
    data = resp.json()
    return "".join(seg[0] for seg in data[0] if seg and seg[0]).strip()


def _translate_chunk_free_fallback(chunk: list[SubtitleLine]) -> dict[int, _TranslatedItem]:
    """Translate a batch of subtitle lines using deep-translator GoogleTranslator (with gtx backup)."""
    cleaned_inputs = [
        re.sub(r"\s+", " ", (line.original_text or "").strip()) for line in chunk
    ]
    joined = "\n".join(cleaned_inputs)

    translated_parts: Optional[list[str]] = None

    # 1. Primary $0 fallback: deep-translator GoogleTranslator(source="auto", target="km")
    try:
        out = GoogleTranslator(source="auto", target="km").translate(joined)
        parts = [p.strip() for p in (out or "").split("\n")]
        if len(parts) == len(chunk) and all(parts):
            translated_parts = parts
    except Exception as exc:
        logger.warning("deep-translator GoogleTranslator batch failed (%s): %s", type(exc).__name__, exc)

    # 2. Secondary backup if GoogleTranslator web endpoint hit 429 TooManyRequests
    if translated_parts is None:
        try:
            out = _translate_text_via_gtx(joined)
            parts = [p.strip() for p in out.split("\n")]
            if len(parts) == len(chunk) and all(parts):
                translated_parts = parts
        except Exception as exc:
            logger.warning("GTX batch fallback failed (%s): %s", type(exc).__name__, exc)

    # 3. Line-by-line guarantee if newline count differed
    if translated_parts is None:
        translated_parts = []
        for text in cleaned_inputs:
            kh_line = ""
            try:
                kh_line = (GoogleTranslator(source="auto", target="km").translate(text) or "").strip()
            except Exception:
                try:
                    kh_line = _translate_text_via_gtx(text)
                except Exception as line_exc:
                    logger.warning("Fallback failed for line '%s': %s", text[:40], line_exc)
                    kh_line = text
            translated_parts.append(kh_line or text)

    out_map: dict[int, _TranslatedItem] = {}
    for line, kh_text in zip(chunk, translated_parts):
        out_map[line.id] = _TranslatedItem(
            id=line.id,
            khmer_text=kh_text or line.original_text,
            gender=line.speaker_gender or "unknown",
            speaker_gender=line.speaker_gender or "unknown",
        )
    return out_map


def _translate_remaining_with_free_fallback(
    lines_to_translate: list[SubtitleLine],
) -> dict[int, _TranslatedItem]:
    """Translate remaining subtitle lines concurrently in batches via GoogleTranslator."""
    if not lines_to_translate:
        return {}

    chunk_size = 18
    chunks = [
        lines_to_translate[i : i + chunk_size]
        for i in range(0, len(lines_to_translate), chunk_size)
    ]

    merged: dict[int, _TranslatedItem] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for chunk_map in pool.map(_translate_chunk_free_fallback, chunks):
            merged.update(chunk_map)
    return merged


def translate_subtitles_to_khmer(
    lines: list[SubtitleLine],
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
    source_language: str = "Chinese/English",
    storytelling_style: str = "natural Cambodian drama dubbing",
) -> tuple[list[SubtitleLine], str, str]:
    """Translate subtitle lines to Khmer using Gemini primary + automatic free fallback.

    Returns `(translated_lines, engine, notice)`.
    """
    if not lines:
        return [], "gemini", "No subtitle lines to translate."

    translatable = [line for line in lines if (line.original_text or "").strip()]
    if not translatable:
        return list(lines), "gemini", "No non-empty subtitle lines to translate."

    resolved_key = (api_key or settings.gemini_api_key or "").strip()
    chosen_model = resolve_gemini_model(model_name)

    updated_map: dict[int, _TranslatedItem] = {}
    engine = "gemini"
    notice = f"Translated using Gemini ({chosen_model})"
    fallback_reason: Optional[str] = None

    if not resolved_key:
        fallback_reason = "No Gemini API key set"
    else:
        client = genai.Client(api_key=resolved_key)
        batch_size = 35

        for start_idx in range(0, len(translatable), batch_size):
            batch = translatable[start_idx : start_idx + batch_size]
            prev_context = translatable[max(0, start_idx - 3) : start_idx]

            payload = {
                "source_language": source_language,
                "style": storytelling_style,
                "previous_context": [
                    {
                        "id": item.id,
                        "text": item.original_text,
                        "khmer": (
                            updated_map[item.id].khmer_text
                            if item.id in updated_map
                            else item.khmer_text
                        ),
                    }
                    for item in prev_context
                ],
                "lines_to_translate": [
                    {
                        "id": item.id,
                        "duration_sec": round(
                            max(0.2, (item.end_ms - item.start_ms) / 1000.0), 2
                        ),
                        "text": item.original_text,
                    }
                    for item in batch
                ],
            }

            try:
                translated_items = _translate_single_batch(client, chosen_model, payload)
                for item in translated_items:
                    if item.khmer_text:
                        updated_map[item.id] = item
            except Exception as exc:
                fallback_reason = _classify_gemini_fallback_reason(exc)
                logger.warning(
                    "Falling back to free GoogleTranslator (%s): %s",
                    fallback_reason,
                    exc,
                )
                break

    # Populate any lines not yet translated by Gemini using automatic $0 fallback
    remaining = [
        item
        for item in translatable
        if item.id not in updated_map or not updated_map[item.id].khmer_text
    ]
    if remaining:
        fallback_map = _translate_remaining_with_free_fallback(remaining)
        updated_map.update(fallback_map)
        engine = "free-fallback"
        reason_prefix = fallback_reason or "Gemini omitted lines"
        notice = f"{reason_prefix} — translated using Free Fallback"

    result: list[SubtitleLine] = []
    for line in lines:
        translated = updated_map.get(line.id)
        if translated and translated.khmer_text:
            gender = (translated.speaker_gender or translated.gender or "unknown").lower()
            if gender not in ("male", "female", "unknown"):
                gender = "unknown"
            line_copy = line.model_copy(
                update={
                    "khmer_text": translated.khmer_text.strip(),
                    "speaker_gender": gender,
                    "voice": _map_voice(gender, line.voice),
                }
            )
            result.append(line_copy)
        else:
            result.append(line)

    return result, engine, notice


def _build_recap_fallback_segments(
    lines: list[SubtitleLine],
    video_duration_ms: Optional[int],
    narrator_voice: str,
    target_segments: int,
) -> list[SubtitleLine]:
    """Build timed Movie Recap segments via free GoogleTranslator fallback."""
    non_empty = [
        l for l in sorted(lines, key=lambda x: x.start_ms)
        if (l.original_text or l.khmer_text or "").strip()
    ]
    if not non_empty:
        return []

    seg_count = max(1, min(target_segments, len(non_empty)))
    chunk_size = max(1, (len(non_empty) + seg_count - 1) // seg_count)

    grouped: list[SubtitleLine] = []
    for i in range(0, len(non_empty), chunk_size):
        group = non_empty[i : i + chunk_size]
        start_ms = group[0].start_ms
        end_ms = max(start_ms + 1500, group[-1].end_ms)
        if video_duration_ms and end_ms > video_duration_ms:
            end_ms = max(start_ms + 500, video_duration_ms)

        # Combine first & key cues concisely for recap summary
        sample_texts = [
            (g.original_text or g.khmer_text).strip()
            for g in group[:3]
            if (g.original_text or g.khmer_text).strip()
        ]
        joined_src = " ".join(sample_texts)[:240]
        grouped.append(
            SubtitleLine(
                id=len(grouped) + 1,
                start_ms=start_ms,
                end_ms=end_ms,
                start_srt=ms_to_srt(start_ms),
                end_srt=ms_to_srt(end_ms),
                original_text=joined_src,
                khmer_text=group[0].khmer_text.strip() if all(g.khmer_text.strip() for g in group) else "",
                voice=narrator_voice,
                speaker_gender="female" if "Sreymom" in narrator_voice else "male",
            )
        )

    need_translate = [seg for seg in grouped if not seg.khmer_text]
    if need_translate:
        translated_map = _translate_remaining_with_free_fallback(need_translate)
        for idx, seg in enumerate(grouped):
            item = translated_map.get(seg.id)
            if item and item.khmer_text:
                grouped[idx] = seg.model_copy(update={"khmer_text": item.khmer_text})
    else:
        for idx, seg in enumerate(grouped):
            merged_kh = " ".join(
                (g.khmer_text or "").strip() for g in non_empty[idx * chunk_size : (idx + 1) * chunk_size][:2]
            ).strip()
            grouped[idx] = seg.model_copy(update={"khmer_text": merged_kh or seg.khmer_text})

    return grouped


def generate_khmer_recap_script(
    lines: list[SubtitleLine],
    video_duration_ms: Optional[int] = None,
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
    narrator_voice: str = "km-KH-PisethNeural",
    target_segments: int = 6,
    style: str = "engaging TikTok/Reels Cambodian movie recap storytelling",
) -> tuple[list[SubtitleLine], str, str]:
    """Generate a dramatic Khmer Movie Recap storytelling script split into timed segments."""
    if not lines:
        return [], "gemini", "No subtitle lines available to generate recap script."

    sorted_lines = [
        l for l in sorted(lines, key=lambda x: x.start_ms)
        if (l.original_text or l.khmer_text or "").strip()
    ]
    if not sorted_lines:
        return [], "gemini", "No dialogue text available to generate recap script."

    resolved_key = (api_key or settings.gemini_api_key or "").strip()
    chosen_model = resolve_gemini_model(model_name)
    default_gender = "female" if "Sreymom" in narrator_voice else "male"

    if resolved_key:
        client = genai.Client(api_key=resolved_key)
        payload = {
            "style": style,
            "target_segments": target_segments,
            "video_duration_ms": video_duration_ms or sorted_lines[-1].end_ms,
            "source_dialogue": [
                {
                    "id": l.id,
                    "start_ms": l.start_ms,
                    "end_ms": l.end_ms,
                    "text": (l.original_text or l.khmer_text).strip(),
                }
                for l in sorted_lines[:140]
            ],
        }
        prompt = (
            "Summarize this drama into an engaging TikTok/Reels Cambodian Khmer movie recap narration script:\n"
            + json.dumps(payload, ensure_ascii=False)
        )

        last_exc: Optional[Exception] = None
        for attempt in range(1, 4):
            try:
                config_kwargs: dict[str, Any] = {
                    "system_instruction": RECAP_SYSTEM_INSTRUCTION,
                    "response_mime_type": "application/json",
                    "temperature": 0.5,
                }
                if attempt < 3:
                    config_kwargs["response_schema"] = _RecapOutput

                response = client.models.generate_content(
                    model=chosen_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(**config_kwargs),
                )
                raw_text = (getattr(response, "text", None) or "").strip()
                data = _extract_json_value(raw_text)
                raw_segs = data.get("segments") if isinstance(data, dict) else data
                if not isinstance(raw_segs, list) or not raw_segs:
                    raise ValueError("Recap JSON contained zero segments.")

                recap_lines: list[SubtitleLine] = []
                for idx, entry in enumerate(raw_segs, start=1):
                    if not isinstance(entry, dict):
                        continue
                    kh = str(entry.get("khmer_text") or entry.get("khmer") or "").strip()
                    if not kh:
                        continue
                    s_ms = max(0, int(entry.get("start_ms", 0)))
                    e_ms = max(s_ms + 800, int(entry.get("end_ms", s_ms + 3000)))
                    recap_lines.append(
                        SubtitleLine(
                            id=idx,
                            start_ms=s_ms,
                            end_ms=e_ms,
                            start_srt=ms_to_srt(s_ms),
                            end_srt=ms_to_srt(e_ms),
                            original_text=str(entry.get("original_summary") or "").strip(),
                            khmer_text=kh,
                            voice=narrator_voice,
                            speaker_gender=default_gender,
                        )
                    )
                if recap_lines:
                    return (
                        recap_lines,
                        "gemini",
                        f"Generated {len(recap_lines)}-segment Khmer Recap Script using Gemini ({chosen_model}).",
                    )
                raise ValueError("Parsed recap segments were empty.")
            except Exception as exc:
                last_exc = exc
                logger.warning("Gemini recap attempt %d/3 failed: %s", attempt, exc)
                if _is_non_retryable_error(exc) or attempt >= 3:
                    break
                time.sleep(0.6 * attempt)

        reason = _classify_gemini_fallback_reason(last_exc or RuntimeError("Gemini unavailable"))
    else:
        reason = "No Gemini API key set"

    fallback_lines = _build_recap_fallback_segments(
        sorted_lines, video_duration_ms, narrator_voice, target_segments
    )
    return (
        fallback_lines,
        "free-fallback",
        f"{reason} — generated {len(fallback_lines)}-segment Khmer Recap Script using Free Fallback.",
    )


def generate_viral_metadata(
    lines: list[SubtitleLine],
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
    video_title: Optional[str] = None,
) -> tuple[list[str], str, list[str], str, str]:
    """Generate 3 Khmer viral hook titles, social caption, and hashtags with fallback."""
    snippets = [
        (l.khmer_text or l.original_text or "").strip()
        for l in lines
        if (l.khmer_text or l.original_text or "").strip()
    ]
    resolved_key = (api_key or settings.gemini_api_key or "").strip()
    chosen_model = resolve_gemini_model(model_name)

    if resolved_key and snippets:
        client = genai.Client(api_key=resolved_key)
        payload = {
            "video_title": (video_title or "").strip(),
            "script_lines": snippets[:60],
        }
        prompt = (
            "Generate 3 viral Khmer hook titles, 1 Facebook/TikTok/YouTube caption, and hashtags for this drama:\n"
            + json.dumps(payload, ensure_ascii=False)
        )
        last_exc: Optional[Exception] = None
        for attempt in range(1, 4):
            try:
                config_kwargs: dict[str, Any] = {
                    "system_instruction": VIRAL_SYSTEM_INSTRUCTION,
                    "response_mime_type": "application/json",
                    "temperature": 0.65,
                }
                if attempt < 3:
                    config_kwargs["response_schema"] = _ViralMetaOutput

                response = client.models.generate_content(
                    model=chosen_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(**config_kwargs),
                )
                raw_text = (getattr(response, "text", None) or "").strip()
                data = _extract_json_value(raw_text)
                if isinstance(data, dict):
                    hooks = [str(h).strip() for h in (data.get("hooks") or []) if str(h).strip()][:3]
                    caption = str(data.get("caption") or "").strip()
                    hashtags = [
                        (str(t).strip() if str(t).strip().startswith("#") else f"#{str(t).strip()}")
                        for t in (data.get("hashtags") or [])
                        if str(t).strip()
                    ]
                    if hooks and caption:
                        return (
                            hooks,
                            caption,
                            hashtags or ["#រឿងភាគចិន", "#VoxaKH", "#KhmerDubbing", "#ReelsKH"],
                            "gemini",
                            f"Generated viral metadata using Gemini ({chosen_model}).",
                        )
                raise ValueError("Invalid viral metadata JSON.")
            except Exception as exc:
                last_exc = exc
                logger.warning("Gemini viral-meta attempt %d/3 failed: %s", attempt, exc)
                if _is_non_retryable_error(exc) or attempt >= 3:
                    break
                time.sleep(0.6 * attempt)
        reason = _classify_gemini_fallback_reason(last_exc or RuntimeError("Gemini unavailable"))
    else:
        reason = "No Gemini API key set" if not resolved_key else "No subtitle script loaded"

    # Graceful offline / free fallback
    khmer_cues = [l.khmer_text.strip() for l in lines if (l.khmer_text or "").strip()]
    lead = khmer_cues[0][:70] if khmer_cues else "រឿងភាគកំពុងល្បីខ្លាំង ដែលមិនគួររំលង!"
    hooks = [
        f"🔥 {lead}",
        "😱 ឈុតឆាកក្ដៅគគុក! តើរឿងនេះនឹងបញ្ចប់បែបណា?",
        "💔 ការពិតដែលអ្នកមិននឹកស្មានដល់នៅភាគនេះ!",
    ]
    caption = (
        f"🎬 {lead}\n"
        "👉 ទស្សនាដល់ចប់ដើម្បីដឹងការពិត! កុំភ្លេច Like, Share និង Follow ដើម្បីទស្សនាភាគបន្ដ។"
    )
    hashtags = [
        "#រឿងភាគចិន",
        "#សង្ខេបរឿង",
        "#រឿងនិយាយខ្មែរ",
        "#VoxaKH",
        "#KhmerDubbing",
        "#CDrama",
        "#TikTokKH",
        "#ReelsCambodia",
    ]
    return (
        hooks,
        caption,
        hashtags,
        "free-fallback",
        f"{reason} — generated Khmer viral metadata using Free Fallback.",
    )
