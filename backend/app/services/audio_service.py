"""Audio source separation service using Demucs (`htdemucs`) to keep BGM/SFX without vocals."""

import asyncio
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys

from app.config import AUDIO_DIR
from app.models import AudioSeparateResponse
from app.services.ffmpeg_utils import (
    get_ffmpeg_path,
    get_ffprobe_path,
    subprocess_no_window_kwargs,
)
from app.services.whisper_service import find_video_file


logger = logging.getLogger(__name__)


def _has_audio_stream(video_path: Path) -> bool:
    ffprobe = get_ffprobe_path()
    proc = subprocess.run(
        [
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
        ],
        capture_output=True,
        text=True,
        **subprocess_no_window_kwargs(),
    )
    return proc.returncode == 0 and bool(proc.stdout.strip())


def separate_vocals_demucs_sync(video_id: str) -> AudioSeparateResponse:
    """Extract `no_vocals.wav` (BGM + SFX only) via Demucs `htdemucs` and cache per video_id."""
    video_path = find_video_file(video_id)
    out_dir = AUDIO_DIR / video_id
    out_dir.mkdir(parents=True, exist_ok=True)
    cached_no_vocals = out_dir / "no_vocals.wav"

    if cached_no_vocals.exists() and cached_no_vocals.stat().st_size > 44:
        return AudioSeparateResponse(
            video_id=video_id,
            has_no_vocals=True,
            no_vocals_url=f"/media/audio/{video_id}/no_vocals.wav",
            cached=True,
            notice="Loaded cached BGM/SFX track (Demucs).",
        )

    if not _has_audio_stream(video_path):
        return AudioSeparateResponse(
            video_id=video_id,
            has_no_vocals=False,
            no_vocals_url=None,
            cached=False,
            notice="Video has no audio stream; falling back to dubbed Khmer voice only.",
        )

    ffmpeg = get_ffmpeg_path()
    ffprobe = get_ffprobe_path()
    source_wav = out_dir / "source_44k.wav"
    demucs_tmp_out = out_dir / "_demucs_tmp"

    try:
        extract_proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(video_path),
                "-vn",
                "-acodec",
                "pcm_s16le",
                "-ar",
                "44100",
                "-ac",
                "2",
                str(source_wav),
            ],
            capture_output=True,
            text=True,
            **subprocess_no_window_kwargs(),
        )
        if extract_proc.returncode != 0 or not source_wav.exists():
            raise RuntimeError(f"FFmpeg WAV extraction failed: {extract_proc.stderr[-400:]}")

        env = os.environ.copy()
        ffmpeg_dirs = os.pathsep.join(
            {str(Path(ffmpeg).parent), str(Path(ffprobe).parent)}
        )
        env["PATH"] = ffmpeg_dirs + os.pathsep + env.get("PATH", "")

        demucs_cmd = [
            sys.executable,
            "-m",
            "demucs",
            "--two-stems=vocals",
            "-n",
            "htdemucs",
            "-d",
            "cpu",
            "-o",
            str(demucs_tmp_out),
            str(source_wav),
        ]
        demucs_proc = subprocess.run(
            demucs_cmd,
            capture_output=True,
            text=True,
            env=env,
            **subprocess_no_window_kwargs(),
        )
        if demucs_proc.returncode != 0:
            err_msg = (demucs_proc.stderr or demucs_proc.stdout or "").strip()[-500:]
            raise RuntimeError(f"Demucs exited with code {demucs_proc.returncode}: {err_msg}")

        produced = demucs_tmp_out / "htdemucs" / source_wav.stem / "no_vocals.wav"
        if not produced.exists() or produced.stat().st_size <= 44:
            raise RuntimeError("Demucs completed without producing no_vocals.wav.")

        shutil.move(str(produced), str(cached_no_vocals))
        return AudioSeparateResponse(
            video_id=video_id,
            has_no_vocals=True,
            no_vocals_url=f"/media/audio/{video_id}/no_vocals.wav",
            cached=False,
            notice="Separated pure BGM & SFX (vocals removed via Demucs).",
        )
    except Exception as exc:
        logger.warning("Demucs separation failed for video_id=%s: %s", video_id, exc)
        return AudioSeparateResponse(
            video_id=video_id,
            has_no_vocals=False,
            no_vocals_url=None,
            cached=False,
            notice=f"Demucs unavailable ({exc}); gracefully falling back to Khmer voice only.",
        )
    finally:
        source_wav.unlink(missing_ok=True)
        shutil.rmtree(demucs_tmp_out, ignore_errors=True)


async def separate_vocals_demucs(video_id: str) -> AudioSeparateResponse:
    """Async wrapper running Demucs separation in a worker thread."""
    return await asyncio.to_thread(separate_vocals_demucs_sync, video_id)
