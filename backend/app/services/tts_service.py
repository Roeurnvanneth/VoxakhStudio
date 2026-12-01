"""Khmer TTS generation with hash caching, 2-fail Edge-TTS circuit breaker, and gTTS fallback."""

import asyncio
import hashlib
import logging
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Optional
import unicodedata

import edge_tts
from gtts import gTTS

from app.config import AUDIO_DIR
from app.models import SubtitleLine, TTSBatchResponse, TTSResult
from app.services.ffmpeg_utils import (
    get_ffmpeg_path,
    get_ffprobe_path,
    subprocess_no_window_kwargs,
)


logger = logging.getLogger(__name__)

MAX_AUTO_FIT_SPEED = 1.15
NEXT_LINE_GAP_MS = 100

# Match CJK/Han/Kana/Hangul characters so non-Khmer source text isn't fed to Khmer TTS
_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]+")
_KHMER_LETTER_RE = re.compile(r"[\u1780-\u17D2]")


class _EdgeCircuitBreaker:
    """2-fail circuit breaker that switches to gTTS when Edge-TTS is rate-limited."""

    def __init__(self, threshold: int = 2, cooldown_sec: float = 45.0) -> None:
        self.threshold = threshold
        self.cooldown_sec = cooldown_sec
        self.consecutive_failures = 0
        self.opened_at: Optional[float] = None

    def is_open(self) -> bool:
        if self.opened_at is None:
            return False
        if (time.monotonic() - self.opened_at) >= self.cooldown_sec:
            # Half-open after cooldown
            self.opened_at = None
            self.consecutive_failures = 0
            return False
        return True

    def record_success(self) -> None:
        self.consecutive_failures = 0
        self.opened_at = None

    def record_failure(self) -> bool:
        self.consecutive_failures += 1
        if self.consecutive_failures >= self.threshold:
            if self.opened_at is None:
                logger.warning(
                    "Edge-TTS circuit breaker tripped (%d consecutive failures); "
                    "switching immediately to gTTS fallback for %.0fs.",
                    self.consecutive_failures,
                    self.cooldown_sec,
                )
            self.opened_at = time.monotonic()
            return True
        return False


_EDGE_BREAKER = _EdgeCircuitBreaker(threshold=2, cooldown_sec=45.0)


def sanitize_khmer_tts_text(raw_text: Optional[str]) -> str:
    """Clean Khmer text for TTS; return '' if empty, punctuation-only, or non-Khmer."""
    text = (raw_text or "").strip()
    if not text:
        return ""

    text = _CJK_RE.sub(" ", text)
    text = re.sub(r"[<>&\x00-\x1f\x7f]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ""

    if not _KHMER_LETTER_RE.search(text):
        return ""

    if not any(unicodedata.category(ch)[0] in ("L", "N") for ch in text):
        return ""

    return text


def _compute_raw_hash(clean_text: str, voice: str, rate_percent: int, pitch_hz: int) -> str:
    payload = f"{clean_text}|{voice}|{int(rate_percent)}|{int(pitch_hz)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]


def _compute_fit_hash(raw_hash: str, allowed_ms: int, auto_fit: bool) -> str:
    payload = f"{raw_hash}|{int(allowed_ms)}|{int(bool(auto_fit))}|{MAX_AUTO_FIT_SPEED}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]


def _format_rate(rate_percent: int) -> str:
    clamped = max(-50, min(120, int(rate_percent)))
    return f"{clamped:+d}%"


def _format_pitch(pitch_hz: int) -> str:
    clamped = max(-30, min(30, int(pitch_hz)))
    return f"{clamped:+d}Hz"


def _probe_duration_ms(audio_path: Path) -> int:
    ffprobe = get_ffprobe_path()
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        **subprocess_no_window_kwargs(),
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"ffprobe failed for {audio_path.name}: {proc.stderr}")
    return max(1, int(round(float(proc.stdout.strip()) * 1000)))


def _build_atempo_filter(speed_factor: float) -> str:
    """Chain FFmpeg atempo filters cleanly (each filter accepts 0.5..2.0)."""
    remaining = max(0.5, speed_factor)
    filters: list[str] = []
    while remaining > 2.0:
        filters.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        filters.append("atempo=0.5")
        remaining /= 0.5
    filters.append(f"atempo={remaining:.4f}")
    return ",".join(filters)


def _apply_ffmpeg_speedup(src_path: Path, dst_path: Path, speed_factor: float) -> None:
    ffmpeg = get_ffmpeg_path()
    atempo_chain = _build_atempo_filter(speed_factor)
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(src_path),
        "-filter:a",
        atempo_chain,
        "-vn",
        str(dst_path),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        **subprocess_no_window_kwargs(),
    )
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg atempo failed: {proc.stderr[-500:]}")


def _synthesize_gtts_sync(text: str, output_path: Path) -> None:
    """Synchronous $0 gTTS Khmer synthesis fallback."""
    tts = gTTS(text=text, lang="km")
    tts.save(str(output_path))
    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError("gTTS produced an empty audio file.")


async def _synthesize_edge_tts(
    text: str,
    voice: str,
    rate_percent: int,
    pitch_hz: int,
    output_path: Path,
    edge_semaphore: Optional[asyncio.Semaphore] = None,
    gtts_semaphore: Optional[asyncio.Semaphore] = None,
    breaker: Optional[_EdgeCircuitBreaker] = None,
) -> str:
    """Synthesize Khmer speech with Edge-TTS (Semaphore 3) + 2-fail circuit breaker to gTTS (Semaphore 6)."""
    clean_text = sanitize_khmer_tts_text(text)
    if not clean_text:
        raise ValueError("No speakable Khmer text provided for TTS synthesis.")

    active_breaker = breaker or _EDGE_BREAKER

    if not active_breaker.is_open():
        for attempt in range(1, 3):  # max 2 attempts before tripping circuit breaker
            try:
                if edge_semaphore is not None:
                    async with edge_semaphore:
                        communicate = edge_tts.Communicate(
                            text=clean_text,
                            voice=voice,
                            rate=_format_rate(rate_percent),
                            pitch=_format_pitch(pitch_hz),
                        )
                        await communicate.save(str(output_path))
                        await asyncio.sleep(0.15)
                else:
                    communicate = edge_tts.Communicate(
                        text=clean_text,
                        voice=voice,
                        rate=_format_rate(rate_percent),
                        pitch=_format_pitch(pitch_hz),
                    )
                    await communicate.save(str(output_path))

                if not output_path.exists() or output_path.stat().st_size == 0:
                    raise RuntimeError("Edge-TTS produced an empty audio file.")
                active_breaker.record_success()
                return "edge-tts"
            except Exception as exc:
                output_path.unlink(missing_ok=True)
                tripped = active_breaker.record_failure()
                logger.warning(
                    "Edge-TTS attempt %d/2 failed for '%s' (%s: %s)",
                    attempt,
                    clean_text[:30],
                    type(exc).__name__,
                    exc,
                )
                if tripped or attempt >= 2:
                    break
                await asyncio.sleep(0.35)

    # Immediate gTTS fallback under Semaphore(6)
    if gtts_semaphore is not None:
        async with gtts_semaphore:
            await asyncio.to_thread(_synthesize_gtts_sync, clean_text, output_path)
    else:
        await asyncio.to_thread(_synthesize_gtts_sync, clean_text, output_path)
    return "gtts"


def compute_allowed_duration_ms(line: SubtitleLine, next_start_ms: Optional[int]) -> int:
    """Compute available window up to 0.1s before the next subtitle line starts."""
    base_duration = max(350, line.end_ms - line.start_ms)
    if next_start_ms is not None and next_start_ms > line.start_ms:
        gap_limit = max(350, next_start_ms - line.start_ms - NEXT_LINE_GAP_MS)
        return max(base_duration, gap_limit) if next_start_ms >= line.end_ms else gap_limit
    return base_duration


async def generate_line_tts(
    video_id: str,
    line: SubtitleLine,
    next_start_ms: Optional[int] = None,
    rate_percent: int = -5,
    pitch_hz: int = 0,
    auto_fit: bool = True,
    edge_semaphore: Optional[asyncio.Semaphore] = None,
    gtts_semaphore: Optional[asyncio.Semaphore] = None,
    breaker: Optional[_EdgeCircuitBreaker] = None,
) -> TTSResult:
    """Generate Khmer speech for one subtitle line with hash caching and 1.15x atempo cap."""
    clean_text = sanitize_khmer_tts_text(line.khmer_text)
    if not clean_text:
        raise ValueError(
            f"Subtitle line #{line.id} has no speakable Khmer text. Please translate to Khmer first."
        )

    line_dir = AUDIO_DIR / video_id
    cache_dir = AUDIO_DIR / "_cache"
    line_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    final_path = line_dir / f"line_{line.id}.mp3"
    allowed_ms = compute_allowed_duration_ms(line, next_start_ms)

    raw_hash = _compute_raw_hash(clean_text, line.voice, rate_percent, pitch_hz)
    fit_hash = _compute_fit_hash(raw_hash, allowed_ms, auto_fit)
    cached_fit = cache_dir / f"fit_{fit_hash}.mp3"
    cached_fit_meta = cache_dir / f"fit_{fit_hash}.meta"

    # 1. Fast path: exact fitted clip already cached by content+voice+rate+pitch+window
    if cached_fit.exists() and cached_fit.stat().st_size > 0 and cached_fit_meta.exists():
        try:
            meta_parts = cached_fit_meta.read_text(encoding="utf-8").strip().split("|")
            cached_ms = int(meta_parts[0])
            cached_speed = float(meta_parts[1])
            cached_engine = meta_parts[2] if len(meta_parts) > 2 else "cached"
            await asyncio.to_thread(shutil.copy2, cached_fit, final_path)
            return TTSResult(
                line_id=line.id,
                audio_url=f"/media/audio/{video_id}/line_{line.id}.mp3",
                audio_duration_ms=cached_ms,
                allowed_duration_ms=allowed_ms,
                applied_speed=cached_speed,
                engine=cached_engine,
            )
        except Exception:
            pass

    # 2. Check raw clip cache by hash of (text, voice, rate, pitch)
    cached_raw = cache_dir / f"raw_{raw_hash}.mp3"
    cached_raw_meta = cache_dir / f"raw_{raw_hash}.meta"
    raw_tmp = line_dir / f"line_{line.id}_raw.mp3"

    if cached_raw.exists() and cached_raw.stat().st_size > 0 and cached_raw_meta.exists():
        meta_parts = cached_raw_meta.read_text(encoding="utf-8").strip().split("|")
        actual_ms = int(meta_parts[0])
        engine_used = meta_parts[1] if len(meta_parts) > 1 else "edge-tts"
        await asyncio.to_thread(shutil.copy2, cached_raw, raw_tmp)
    else:
        engine_used = await _synthesize_edge_tts(
            clean_text,
            line.voice,
            rate_percent,
            pitch_hz,
            raw_tmp,
            edge_semaphore=edge_semaphore,
            gtts_semaphore=gtts_semaphore,
            breaker=breaker,
        )
        actual_ms = await asyncio.to_thread(_probe_duration_ms, raw_tmp)
        await asyncio.to_thread(shutil.copy2, raw_tmp, cached_raw)
        cached_raw_meta.write_text(f"{actual_ms}|{engine_used}", encoding="utf-8")

    applied_speed = 1.0
    if auto_fit and actual_ms > allowed_ms:
        capped_ratio = min(MAX_AUTO_FIT_SPEED, max(1.01, (actual_ms / allowed_ms) * 1.01))
        await asyncio.to_thread(_apply_ffmpeg_speedup, raw_tmp, final_path, capped_ratio)
        actual_ms = await asyncio.to_thread(_probe_duration_ms, final_path)
        applied_speed = round(capped_ratio, 2)
    else:
        raw_tmp.replace(final_path)

    raw_tmp.unlink(missing_ok=True)

    await asyncio.to_thread(shutil.copy2, final_path, cached_fit)
    cached_fit_meta.write_text(
        f"{actual_ms}|{applied_speed}|{engine_used}", encoding="utf-8"
    )

    return TTSResult(
        line_id=line.id,
        audio_url=f"/media/audio/{video_id}/line_{line.id}.mp3",
        audio_duration_ms=actual_ms,
        allowed_duration_ms=allowed_ms,
        applied_speed=applied_speed,
        engine=engine_used,
    )


async def generate_batch_tts(
    video_id: str,
    lines: list[SubtitleLine],
    rate_percent: int = -5,
    pitch_hz: int = 0,
    auto_fit: bool = True,
) -> TTSBatchResponse:
    """Generate Khmer speech concurrently using Edge-TTS (Semaphore 3) + gTTS fallback (Semaphore 6)."""
    edge_semaphore = asyncio.Semaphore(3)
    gtts_semaphore = asyncio.Semaphore(6)
    batch_breaker = _EdgeCircuitBreaker(threshold=2, cooldown_sec=45.0)
    sorted_lines = sorted(lines, key=lambda item: item.start_ms)

    speakable_indices: list[tuple[int, SubtitleLine]] = []
    skipped_count = 0

    for idx, line in enumerate(sorted_lines):
        if not sanitize_khmer_tts_text(line.khmer_text):
            skipped_count += 1
            continue
        speakable_indices.append((idx, line))

    if not speakable_indices:
        return TTSBatchResponse(
            results=[],
            skipped_count=skipped_count,
            failed_count=0,
            fallback_count=0,
            notice="No speakable Khmer text found. Please translate subtitles to Khmer first.",
        )

    async def _worker(idx: int, line: SubtitleLine) -> TTSResult:
        next_start = (
            sorted_lines[idx + 1].start_ms if idx + 1 < len(sorted_lines) else None
        )
        return await generate_line_tts(
            video_id=video_id,
            line=line,
            next_start_ms=next_start,
            rate_percent=rate_percent,
            pitch_hz=pitch_hz,
            auto_fit=auto_fit,
            edge_semaphore=edge_semaphore,
            gtts_semaphore=gtts_semaphore,
            breaker=batch_breaker,
        )

    tasks = [_worker(idx, line) for idx, line in speakable_indices]
    outcomes = await asyncio.gather(*tasks, return_exceptions=True)

    results: list[TTSResult] = []
    failed_count = 0
    fallback_count = 0

    for (_, line), outcome in zip(speakable_indices, outcomes):
        if isinstance(outcome, Exception):
            failed_count += 1
            logger.warning(
                "TTS failed for line #%s (%s): %s",
                line.id,
                type(outcome).__name__,
                outcome,
            )
        else:
            results.append(outcome)
            if outcome.engine == "gtts":
                fallback_count += 1

    parts = [f"Generated Khmer voices for {len(results)} line(s)"]
    if fallback_count:
        parts.append(f"{fallback_count} via gTTS fallback")
    if skipped_count:
        parts.append(f"{skipped_count} skipped")
    if failed_count:
        parts.append(f"{failed_count} failed")

    return TTSBatchResponse(
        results=results,
        skipped_count=skipped_count,
        failed_count=failed_count,
        fallback_count=fallback_count,
        notice=", ".join(parts) + ".",
    )
