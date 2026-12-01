"""Subtitle extraction service powered by faster-whisper and FFmpeg."""

import logging
import os
from pathlib import Path
import subprocess
import threading
from typing import Optional
import wave

from faster_whisper import WhisperModel
import numpy as np

from app.config import AUDIO_DIR, UPLOAD_DIR, settings
from app.models import ExtractSubtitlesResponse, SubtitleLine
from app.services.ffmpeg_utils import (
    get_ffmpeg_path,
    get_ffprobe_path,
    subprocess_no_window_kwargs,
)
from app.services.srt_utils import ms_to_srt


logger = logging.getLogger(__name__)

_MODEL_CACHE: dict[tuple[str, str, str, int], WhisperModel] = {}
_MODEL_LOCK = threading.Lock()
_ALLOWED_MODELS = {
    "tiny",
    "tiny.en",
    "base",
    "base.en",
    "small",
    "small.en",
    "medium",
    "medium.en",
    "large-v3",
    "turbo",
}


def _get_whisper_model(model_size: str) -> WhisperModel:
    """Return a cached CPU WhisperModel singleton for the given configuration."""
    normalized = (model_size or settings.whisper_model or "tiny").strip().lower()
    if normalized not in _ALLOWED_MODELS:
        raise ValueError(
            f"Unsupported Whisper model '{normalized}'. Choose one of: "
            + ", ".join(sorted(_ALLOWED_MODELS))
        )

    device = (settings.whisper_device or "cpu").strip() or "cpu"
    compute_type = (settings.whisper_compute_type or "int8").strip() or "int8"
    detected_cores = os.cpu_count() or 6
    cpu_threads = max(
        1,
        int(getattr(settings, "whisper_cpu_threads", 0) or max(6, detected_cores)),
    )
    key = (normalized, device, compute_type, cpu_threads)

    with _MODEL_LOCK:
        if key not in _MODEL_CACHE:
            logger.info(
                "Loading faster-whisper model '%s' (device=%s, compute_type=%s, cpu_threads=%d)",
                normalized,
                device,
                compute_type,
                cpu_threads,
            )
            try:
                _MODEL_CACHE[key] = WhisperModel(
                    normalized,
                    device=device,
                    compute_type=compute_type,
                    cpu_threads=cpu_threads,
                    local_files_only=True,
                )
            except Exception:
                _MODEL_CACHE[key] = WhisperModel(
                    normalized,
                    device=device,
                    compute_type=compute_type,
                    cpu_threads=cpu_threads,
                    local_files_only=False,
                )
        return _MODEL_CACHE[key]


def _video_has_audio_stream(video_path: Path) -> bool:
    """Return True if the video file contains at least one audio stream."""
    ffprobe = get_ffprobe_path()
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=codec_type",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(video_path),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        **subprocess_no_window_kwargs(),
    )
    return proc.returncode == 0 and bool(proc.stdout.strip())


def _extract_audio_wav(video_path: Path, wav_path: Path) -> Path:
    """Extract 16kHz mono PCM WAV via FFmpeg, reusing a valid cached file if up to date."""
    if not _video_has_audio_stream(video_path):
        raise ValueError(
            "This video does not have an audio track to extract subtitles from."
        )

    if (
        wav_path.exists()
        and wav_path.stat().st_size > 44
        and wav_path.stat().st_mtime >= video_path.stat().st_mtime
    ):
        return wav_path

    ffmpeg = get_ffmpeg_path()
    tmp_wav = wav_path.with_suffix(".tmp.wav")
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        "16000",
        "-ac",
        "1",
        str(tmp_wav),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        **subprocess_no_window_kwargs(),
    )
    if proc.returncode != 0:
        tmp_wav.unlink(missing_ok=True)
        err_tail = (proc.stderr or "").strip()[-600:]
        raise RuntimeError(f"FFmpeg audio extraction failed: {err_tail}")

    try:
        tmp_wav.replace(wav_path)
        return wav_path
    except OSError:
        # If target is read-only or locked on Windows, pass the freshly written temp WAV
        return tmp_wav


def _load_wav_as_float32(wav_path: Path) -> np.ndarray:
    """Decode a 16kHz mono PCM s16le WAV into float32 waveform without PyAV."""
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        nframes = wf.getnframes()
        if nframes == 0:
            return np.zeros(0, dtype=np.float32)
        if sampwidth != 2 or framerate != 16000:
            raise RuntimeError(
                f"Unexpected WAV format ({framerate}Hz, {sampwidth * 8}-bit); expected 16kHz 16-bit PCM."
            )
        raw_bytes = wf.readframes(nframes)

    pcm = np.frombuffer(raw_bytes, dtype=np.int16)
    if channels > 1:
        usable = (len(pcm) // channels) * channels
        pcm = pcm[:usable].reshape(-1, channels).mean(axis=1).astype(np.int16)
    return pcm.astype(np.float32) / 32768.0


def find_video_file(video_id: str) -> Path:
    """Locate an uploaded video file by its video_id prefix."""
    matches = list(UPLOAD_DIR.glob(f"{video_id}.*"))
    if not matches:
        raise FileNotFoundError(
            f"Uploaded video '{video_id}' was not found. Please upload the MP4 again."
        )
    return matches[0]


def extract_subtitles(
    video_id: str,
    language: Optional[str] = None,
    model_size: Optional[str] = None,
) -> ExtractSubtitlesResponse:
    """Extract speech segments from a video using faster-whisper on Windows CPU."""
    video_path = find_video_file(video_id)
    wav_path = AUDIO_DIR / f"{video_id}_whisper_16k.wav"
    actual_wav = _extract_audio_wav(video_path, wav_path)
    audio_waveform = _load_wav_as_float32(actual_wav)

    chosen_model = (model_size or settings.whisper_model or "tiny").strip().lower()
    lang_arg = language if language and language != "auto" else None

    if audio_waveform.size == 0:
        return ExtractSubtitlesResponse(
            video_id=video_id,
            detected_language=lang_arg or "unknown",
            language_probability=0.0,
            lines=[],
        )

    model = _get_whisper_model(chosen_model)

    segments, info = model.transcribe(
        audio_waveform,
        language=lang_arg,
        beam_size=1,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 350},
    )

    lines: list[SubtitleLine] = []
    for seg in segments:
        text = seg.text.strip()
        if not text:
            continue
        start_ms = max(0, int(round(seg.start * 1000)))
        end_ms = max(start_ms + 250, int(round(seg.end * 1000)))
        lines.append(
            SubtitleLine(
                id=len(lines) + 1,
                start_ms=start_ms,
                end_ms=end_ms,
                start_srt=ms_to_srt(start_ms),
                end_srt=ms_to_srt(end_ms),
                original_text=text,
                khmer_text="",
                voice="km-KH-PisethNeural",
                speaker_gender="unknown",
            )
        )

    return ExtractSubtitlesResponse(
        video_id=video_id,
        detected_language=getattr(info, "language", lang_arg or "unknown"),
        language_probability=round(float(getattr(info, "language_probability", 0.0)), 3),
        lines=lines,
    )
