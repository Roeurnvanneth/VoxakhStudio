"""FastAPI entrypoint and API routes for VoxaKH Studio."""

from pathlib import Path
import logging

from typing import Literal, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import STORAGE_DIR, ensure_storage_dirs, settings
from app.models import (
    AssetUploadResponse,
    AudioSeparateRequest,
    AudioSeparateResponse,
    BatchCancelRequest,
    BatchStartRequest,
    BatchStatusResponse,
    ExtractSubtitlesRequest,
    ExtractSubtitlesResponse,
    LicenseStatusResponse,
    LicenseVerifyRequest,
    RecapRequest,
    RecapResponse,
    RenderRequest,
    RenderResponse,
    TTSBatchRequest,
    TTSBatchResponse,
    TTSLineRequest,
    TTSResult,
    TranslateSubtitlesRequest,
    TranslateSubtitlesResponse,
    VideoMetadata,
    ViralMetaRequest,
    ViralMetaResponse,
)
from app.services.audio_service import separate_vocals_demucs
from app.services.batch_service import cancel_batch_job, get_batch_status, start_batch_job
from app.services.license_service import get_license_status, verify_license_key
from app.services.translation_service import (
    generate_khmer_recap_script,
    generate_viral_metadata,
    translate_subtitles_to_khmer,
)
from app.services.tts_service import generate_batch_tts, generate_line_tts
from app.services.video_service import render_final_mp4, save_uploaded_asset, save_uploaded_video
from app.services.whisper_service import extract_subtitles


ensure_storage_dirs()
logger = logging.getLogger("voxakh")

app = FastAPI(
    title="VoxaKH Studio API",
    description="AI Drama Video Translation & Khmer Voiceover Studio Backend",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve uploaded videos, generated TTS audio clips, and rendered MP4 outputs
app.mount("/media", StaticFiles(directory=str(STORAGE_DIR)), name="media")


@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "app": "VoxaKH Studio"}


@app.post("/api/videos/upload", response_model=VideoMetadata)
async def upload_video(file: UploadFile = File(...)) -> VideoMetadata:
    """Upload an MP4/video file and return its ffprobe metadata."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing uploaded filename.")
    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        return await save_uploaded_video(file.filename, content)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Video upload failed")
        raise HTTPException(
            status_code=500,
            detail=f"Video upload failed ({type(exc).__name__}): {exc}",
        ) from exc


@app.post("/api/subtitles/extract", response_model=ExtractSubtitlesResponse)
def api_extract_subtitles(req: ExtractSubtitlesRequest) -> ExtractSubtitlesResponse:
    """Extract dialogue timestamps & text from uploaded video using faster-whisper."""
    try:
        return extract_subtitles(
            video_id=req.video_id,
            language=req.language,
            model_size=req.model_size,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Subtitle extraction failed for video_id=%s", req.video_id)
        detail = str(exc).strip() or f"{type(exc).__name__} occurred during subtitle extraction."
        raise HTTPException(
            status_code=500,
            detail=f"Subtitle extraction failed ({type(exc).__name__}): {detail}",
        ) from exc


@app.post("/api/subtitles/translate", response_model=TranslateSubtitlesResponse)
def api_translate_subtitles(req: TranslateSubtitlesRequest) -> TranslateSubtitlesResponse:
    """Translate subtitles into natural storytelling Khmer using Gemini API or free fallback."""
    try:
        translated, engine, notice = translate_subtitles_to_khmer(
            lines=req.lines,
            api_key=req.api_key,
            model_name=req.model,
            source_language=req.source_language,
            storytelling_style=req.storytelling_style,
        )
        return TranslateSubtitlesResponse(
            lines=translated,
            engine=engine,
            notice=notice,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Subtitle translation failed")
        raise HTTPException(
            status_code=500,
            detail=f"Translation failed ({type(exc).__name__}): {exc}",
        ) from exc


@app.post("/api/subtitles/recap", response_model=RecapResponse)
def api_generate_recap(req: RecapRequest) -> RecapResponse:
    """Generate a dramatic Khmer Movie Recap storytelling script from subtitles."""
    try:
        recap_lines, engine, notice = generate_khmer_recap_script(
            lines=req.lines,
            video_duration_ms=req.video_duration_ms,
            api_key=req.api_key,
            model_name=req.model,
            narrator_voice=req.narrator_voice,
            target_segments=req.target_segments,
            style=req.style,
        )
        return RecapResponse(lines=recap_lines, engine=engine, notice=notice)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Recap script generation failed")
        raise HTTPException(
            status_code=500,
            detail=f"Recap generation failed ({type(exc).__name__}): {exc}",
        ) from exc


@app.post("/api/tts/line", response_model=TTSResult)
async def api_tts_line(req: TTSLineRequest) -> TTSResult:
    """Generate Khmer audio for a single subtitle line with auto-speed fitting."""
    try:
        return await generate_line_tts(
            video_id=req.video_id,
            line=req.line,
            next_start_ms=req.next_start_ms,
            rate_percent=req.rate_percent,
            pitch_hz=req.pitch_hz,
            auto_fit=req.auto_fit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("TTS line generation failed for line_id=%s", req.line.id)
        raise HTTPException(
            status_code=500,
            detail=f"Voice generation failed ({type(exc).__name__}): {exc}",
        ) from exc


@app.post("/api/tts/batch", response_model=TTSBatchResponse)
async def api_tts_batch(req: TTSBatchRequest) -> TTSBatchResponse:
    """Generate Khmer audio for all subtitle lines with non-overlapping auto-fit."""
    try:
        return await generate_batch_tts(
            video_id=req.video_id,
            lines=req.lines,
            rate_percent=req.rate_percent,
            pitch_hz=req.pitch_hz,
            auto_fit=req.auto_fit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Batch TTS generation failed for video_id=%s", req.video_id)
        raise HTTPException(
            status_code=500,
            detail=f"Batch voice generation failed ({type(exc).__name__}): {exc}",
        ) from exc


@app.post("/api/audio/separate", response_model=AudioSeparateResponse)
async def api_separate_audio(req: AudioSeparateRequest) -> AudioSeparateResponse:
    """Separate pure BGM/SFX from original vocals using Demucs (`htdemucs`)."""
    try:
        return await separate_vocals_demucs(req.video_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Audio separation failed for video_id=%s", req.video_id)
        return AudioSeparateResponse(
            video_id=req.video_id,
            has_no_vocals=False,
            no_vocals_url=None,
            cached=False,
            notice=f"Demucs unavailable ({exc}); gracefully falling back to Khmer voice only.",
        )


@app.get("/api/license/status", response_model=LicenseStatusResponse)
def api_license_status() -> LicenseStatusResponse:
    """Return current machine license activation status."""
    return get_license_status()


@app.post("/api/license/verify", response_model=LicenseStatusResponse)
def api_license_verify(req: LicenseVerifyRequest) -> LicenseStatusResponse:
    """Verify a VoxaKH license key against Supabase and bind to this device."""
    try:
        return verify_license_key(req.license_key, req.device_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("License verification failed")
        raise HTTPException(
            status_code=500,
            detail=f"License verification failed ({type(exc).__name__}): {exc}",
        ) from exc


@app.post("/api/media/upload-asset", response_model=AssetUploadResponse)
async def upload_branding_asset(
    file: UploadFile = File(...),
    asset_type: Literal["logo", "intro", "outro"] = Form("logo"),
) -> AssetUploadResponse:
    """Upload a PNG/JPG watermark logo or Intro/Outro MP4 clip."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing uploaded filename.")
    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded asset file is empty.")
        return await save_uploaded_asset(asset_type, file.filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Asset upload failed")
        raise HTTPException(
            status_code=500,
            detail=f"Asset upload failed ({type(exc).__name__}): {exc}",
        ) from exc


@app.post("/api/subtitles/viral-meta", response_model=ViralMetaResponse)
def api_generate_viral_meta(req: ViralMetaRequest) -> ViralMetaResponse:
    """Generate 3 viral Khmer hook titles, post caption, and hashtags."""
    try:
        hooks, caption, hashtags, engine, notice = generate_viral_metadata(
            lines=req.lines,
            api_key=req.api_key,
            model_name=req.model,
            video_title=req.video_title,
        )
        return ViralMetaResponse(
            hooks=hooks,
            caption=caption,
            hashtags=hashtags,
            engine=engine,
            notice=notice,
        )
    except Exception as exc:
        logger.exception("Viral metadata generation failed")
        raise HTTPException(
            status_code=500,
            detail=f"Viral metadata failed ({type(exc).__name__}): {exc}",
        ) from exc


@app.post("/api/batch/start", response_model=BatchStatusResponse)
async def api_batch_start(req: BatchStartRequest) -> BatchStatusResponse:
    """Start sequential background batch processing for multiple MP4 episodes."""
    try:
        return await start_batch_job(req)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to start batch queue")
        raise HTTPException(
            status_code=500,
            detail=f"Batch queue start failed ({type(exc).__name__}): {exc}",
        ) from exc


@app.get("/api/batch/status", response_model=BatchStatusResponse)
def api_batch_status(batch_id: Optional[str] = Query(default=None)) -> BatchStatusResponse:
    """Get live status of the active or specified batch processing queue."""
    status = get_batch_status(batch_id)
    if not status:
        raise HTTPException(status_code=404, detail="No batch queue job found.")
    return status


@app.post("/api/batch/cancel", response_model=BatchStatusResponse)
def api_batch_cancel(req: BatchCancelRequest) -> BatchStatusResponse:
    """Cancel pending episodes in an active batch queue."""
    status = cancel_batch_job(req.batch_id)
    if not status:
        raise HTTPException(status_code=404, detail="No batch queue job found to cancel.")
    return status


@app.post("/api/render", response_model=RenderResponse)
def api_render_video(req: RenderRequest) -> RenderResponse:
    """Render final MP4 combining video filters, blur box, Khmer subtitles, and mixed audio."""
    try:
        return render_final_mp4(req)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("MP4 render failed for video_id=%s", req.video_id)
        raise HTTPException(
            status_code=500,
            detail=f"MP4 render failed ({type(exc).__name__}): {exc}",
        ) from exc


# Serve built React frontend in Electron / production single-process mode
_FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if (_FRONTEND_DIST / "index.html").is_file():
    _ASSETS_DIR = _FRONTEND_DIST / "assets"
    if _ASSETS_DIR.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_ASSETS_DIR)), name="frontend-assets")

    @app.get("/")
    def serve_frontend_root() -> FileResponse:
        return FileResponse(str(_FRONTEND_DIST / "index.html"))
