"""Sequential background Batch Processing Queue manager for multi-episode auto-pilot."""

import asyncio
import logging
from pathlib import Path
import re
import shutil
import threading
from typing import Optional
import uuid

from app.config import EXPORT_DIR, RENDER_DIR
from app.models import (
    BatchEpisodeState,
    BatchStartRequest,
    BatchStatusResponse,
    RenderRequest,
    SubtitleLine,
)
from app.services.audio_service import separate_vocals_demucs
from app.services.translation_service import (
    generate_khmer_recap_script,
    translate_subtitles_to_khmer,
)
from app.services.tts_service import generate_batch_tts
from app.services.video_service import render_final_mp4
from app.services.whisper_service import extract_subtitles, find_video_file


logger = logging.getLogger(__name__)


class _BatchJob:
    def __init__(self, batch_id: str, export_dir: Path, items: list[BatchEpisodeState]) -> None:
        self.batch_id = batch_id
        self.export_dir = export_dir
        self.items = items
        self.status: str = "running"  # "running" | "completed" | "cancelled"
        self.cancelled = False


_LOCK = threading.Lock()
_JOBS: dict[str, _BatchJob] = {}
_LATEST_BATCH_ID: Optional[str] = None


def _safe_export_name(raw_name: str, video_id: str) -> str:
    stem = Path(raw_name or video_id).stem
    cleaned = re.sub(r"[^a-zA-Z0-9_\-\u1780-\u17FF]+", "_", stem).strip("_")
    return f"{cleaned or video_id}_khmer.mp4"


def _to_status_response(job: _BatchJob) -> BatchStatusResponse:
    with _LOCK:
        completed = sum(1 for it in job.items if it.status == "Done")
        failed = sum(1 for it in job.items if it.status == "Error")
        return BatchStatusResponse(
            batch_id=job.batch_id,
            status=job.status,  # type: ignore[arg-type]
            total=len(job.items),
            completed=completed,
            failed=failed,
            export_dir=str(job.export_dir),
            items=[it.model_copy() for it in job.items],
        )


def get_batch_status(batch_id: Optional[str] = None) -> Optional[BatchStatusResponse]:
    """Return status of the specified batch or latest batch."""
    with _LOCK:
        target_id = batch_id or _LATEST_BATCH_ID
        if not target_id or target_id not in _JOBS:
            return None
        job = _JOBS[target_id]
    return _to_status_response(job)


def cancel_batch_job(batch_id: Optional[str] = None) -> Optional[BatchStatusResponse]:
    """Request cancellation of a running batch job."""
    with _LOCK:
        target_id = batch_id or _LATEST_BATCH_ID
        if not target_id or target_id not in _JOBS:
            return None
        job = _JOBS[target_id]
        job.cancelled = True
        for item in job.items:
            if item.status == "Queued":
                item.status = "Cancelled"
                item.detail = "Cancelled by user"
        if job.status == "running":
            job.status = "cancelled"
    return _to_status_response(job)


async def _run_batch_worker(job: _BatchJob, req: BatchStartRequest) -> None:
    """Process each episode sequentially so CPU and RAM remain stable."""
    try:
        for item in job.items:
            if job.cancelled:
                if item.status == "Queued":
                    item.status = "Cancelled"
                continue

            try:
                # 1. Extract subtitles via Whisper
                item.status = "Extracting"
                item.detail = f"Whisper ({req.whisper_model or 'tiny'})..."
                extract_res = await asyncio.to_thread(
                    extract_subtitles,
                    item.video_id,
                    req.whisper_language,
                    req.whisper_model,
                )
                lines: list[SubtitleLine] = [
                    l.model_copy(update={"voice": req.default_voice})
                    for l in extract_res.lines
                ]
                if not lines:
                    raise ValueError("No dialogue speech segments were detected in this episode.")

                if job.cancelled:
                    item.status = "Cancelled"
                    continue

                # 2. Translate or Recap
                item.status = "Translating"
                item.detail = (
                    "Generating Khmer Recap script..."
                    if req.studio_mode == "recap"
                    else f"Translating {len(lines)} lines..."
                )
                if req.studio_mode == "recap":
                    lines, _, notice = await asyncio.to_thread(
                        generate_khmer_recap_script,
                        lines,
                        None,
                        req.api_key,
                        req.gemini_model,
                        req.default_voice,
                    )
                else:
                    lines, _, notice = await asyncio.to_thread(
                        translate_subtitles_to_khmer,
                        lines,
                        req.api_key,
                        req.gemini_model,
                    )
                item.detail = notice

                if job.cancelled:
                    item.status = "Cancelled"
                    continue

                # 3. Khmer TTS generation
                item.status = "TTS"
                item.detail = f"Synthesizing {len(lines)} Khmer voice clips..."
                tts_res = await generate_batch_tts(
                    video_id=item.video_id,
                    lines=lines,
                    rate_percent=req.rate_percent,
                    pitch_hz=req.pitch_hz,
                    auto_fit=req.auto_fit,
                )
                by_id = {r.line_id: r for r in tts_res.results}
                lines = [
                    l.model_copy(
                        update={
                            "audio_url": by_id[l.id].audio_url,
                            "audio_duration_ms": by_id[l.id].audio_duration_ms,
                            "applied_speed": by_id[l.id].applied_speed,
                        }
                    )
                    if l.id in by_id
                    else l
                    for l in lines
                ]

                if job.cancelled:
                    item.status = "Cancelled"
                    continue

                # 4. Optional Demucs separation
                if req.auto_vocal_removal:
                    item.status = "Separating"
                    item.detail = "Extracting BGM/SFX with Demucs..."
                    await separate_vocals_demucs(item.video_id)

                if job.cancelled:
                    item.status = "Cancelled"
                    continue

                # 5. Render MP4 & save to exports/batch_<id>/
                item.status = "Rendering"
                item.detail = f"Encoding MP4 ({req.editor.aspect_ratio})..."
                render_req = RenderRequest(
                    video_id=item.video_id,
                    lines=lines,
                    editor=req.editor,
                    original_volume=req.original_volume,
                    dubbed_volume=req.dubbed_volume,
                    bgm_volume=req.bgm_volume,
                    burn_subtitles=req.burn_subtitles,
                    auto_vocal_removal=req.auto_vocal_removal,
                )
                render_res = await asyncio.to_thread(render_final_mp4, render_req)

                rendered_path = RENDER_DIR / render_res.filename
                out_name = _safe_export_name(item.filename, item.video_id)
                export_path = job.export_dir / out_name
                job.export_dir.mkdir(parents=True, exist_ok=True)
                await asyncio.to_thread(shutil.move, str(rendered_path), str(export_path))

                item.status = "Done"
                item.output_filename = out_name
                item.download_url = f"/media/exports/batch_{job.batch_id}/{out_name}"
                item.detail = f"Exported ({render_res.duration_sec}s)"
            except Exception as exc:
                logger.exception("Batch item failed for video_id=%s", item.video_id)
                item.status = "Error"
                item.error = f"{type(exc).__name__}: {exc}"
                item.detail = "Failed"
    finally:
        with _LOCK:
            if job.cancelled:
                job.status = "cancelled"
            else:
                job.status = "completed"


async def start_batch_job(req: BatchStartRequest) -> BatchStatusResponse:
    """Create a batch export job and start sequential background execution."""
    global _LATEST_BATCH_ID

    if not req.video_ids:
        raise ValueError("Please upload at least one MP4 episode to start a batch.")

    batch_id = uuid.uuid4().hex[:8]
    export_dir = EXPORT_DIR / f"batch_{batch_id}"
    export_dir.mkdir(parents=True, exist_ok=True)

    items: list[BatchEpisodeState] = []
    for vid in req.video_ids:
        # Validate uploaded file exists
        path = find_video_file(vid)
        display_name = req.filenames.get(vid) or path.name
        items.append(
            BatchEpisodeState(
                video_id=vid,
                filename=display_name,
                status="Queued",
                detail="Waiting in queue",
            )
        )

    job = _BatchJob(batch_id=batch_id, export_dir=export_dir, items=items)
    with _LOCK:
        _JOBS[batch_id] = job
        _LATEST_BATCH_ID = batch_id

    asyncio.create_task(_run_batch_worker(job, req))
    return _to_status_response(job)
