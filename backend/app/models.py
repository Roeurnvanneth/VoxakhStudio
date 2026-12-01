"""Pydantic request and response schemas for VoxaKH Studio."""

from typing import Literal, Optional
from pydantic import BaseModel, Field


VoiceId = Literal["km-KH-PisethNeural", "km-KH-SreymomNeural"]


class VideoMetadata(BaseModel):
    video_id: str
    filename: str
    duration_ms: int
    duration_sec: float
    width: int
    height: int
    fps: float
    has_audio: bool
    video_url: str


class SubtitleLine(BaseModel):
    id: int
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    start_srt: str
    end_srt: str
    original_text: str = ""
    khmer_text: str = ""
    voice: VoiceId = "km-KH-PisethNeural"
    speaker_gender: Optional[Literal["male", "female", "unknown"]] = "unknown"
    audio_url: Optional[str] = None
    audio_duration_ms: Optional[int] = None
    applied_speed: Optional[float] = None


class ExtractSubtitlesRequest(BaseModel):
    video_id: str
    language: Optional[str] = None  # "zh", "en", or None for auto-detect
    model_size: Optional[str] = None


class ExtractSubtitlesResponse(BaseModel):
    video_id: str
    detected_language: str
    language_probability: float
    lines: list[SubtitleLine]


class TranslateSubtitlesRequest(BaseModel):
    lines: list[SubtitleLine]
    api_key: Optional[str] = None
    model: Optional[str] = None
    source_language: str = "Chinese/English"
    storytelling_style: str = "natural Cambodian drama dubbing"


class TranslateSubtitlesResponse(BaseModel):
    lines: list[SubtitleLine]
    engine: str = "gemini"
    notice: str = "Translated using Gemini"


class RecapRequest(BaseModel):
    lines: list[SubtitleLine]
    video_duration_ms: Optional[int] = None
    api_key: Optional[str] = None
    model: Optional[str] = None
    narrator_voice: VoiceId = "km-KH-PisethNeural"
    target_segments: int = Field(default=6, ge=3, le=20)
    style: str = "engaging TikTok/Reels Cambodian movie recap storytelling"


class RecapResponse(BaseModel):
    lines: list[SubtitleLine]
    engine: str = "gemini"
    notice: str = ""


class TTSLineRequest(BaseModel):
    video_id: str
    line: SubtitleLine
    next_start_ms: Optional[int] = None
    rate_percent: int = Field(default=-5, ge=-50, le=100)
    pitch_hz: int = Field(default=0, ge=-30, le=30)
    auto_fit: bool = True


class TTSBatchRequest(BaseModel):
    video_id: str
    lines: list[SubtitleLine]
    rate_percent: int = Field(default=-5, ge=-50, le=100)
    pitch_hz: int = Field(default=0, ge=-30, le=30)
    auto_fit: bool = True


class TTSResult(BaseModel):
    line_id: int
    audio_url: str
    audio_duration_ms: int
    allowed_duration_ms: int
    applied_speed: float
    engine: str = "edge-tts"


class TTSBatchResponse(BaseModel):
    results: list[TTSResult]
    skipped_count: int = 0
    failed_count: int = 0
    fallback_count: int = 0
    notice: str = ""


class BlurBoxConfig(BaseModel):
    enabled: bool = True
    style: Literal["blur", "dark_bar"] = "blur"
    x_percent: float = Field(default=5.0, ge=0.0, le=98.0)
    y_percent: float = Field(default=78.0, ge=0.0, le=98.0)
    width_percent: float = Field(default=90.0, ge=2.0, le=100.0)
    height_percent: float = Field(default=16.0, ge=2.0, le=60.0)
    blur_radius: int = Field(default=24, ge=2, le=40)


class WatermarkConfig(BaseModel):
    enabled: bool = False
    asset_id: Optional[str] = None
    position: Literal["top-left", "top-right", "bottom-left", "bottom-right"] = "top-right"
    scale_percent: float = Field(default=14.0, ge=5.0, le=30.0)
    opacity: float = Field(default=0.85, ge=0.2, le=1.0)


class VideoEditorConfig(BaseModel):
    brightness: float = Field(default=1.0, ge=0.0, le=200.0)
    contrast: float = Field(default=1.0, ge=0.0, le=200.0)
    saturation: float = Field(default=1.0, ge=0.0, le=200.0)
    zoom: float = Field(default=1.0, ge=1.0, le=1.3)
    speed: float = Field(default=1.0, ge=0.8, le=1.3)
    aspect_ratio: Literal["16:9", "9:16"] = "16:9"
    top_title: str = ""
    top_title_color: str = "#FACC15"
    blur_box: BlurBoxConfig = Field(default_factory=BlurBoxConfig)
    watermark: WatermarkConfig = Field(default_factory=WatermarkConfig)
    intro_asset_id: Optional[str] = None
    outro_asset_id: Optional[str] = None


class AssetUploadResponse(BaseModel):
    asset_id: str
    asset_type: Literal["logo", "intro", "outro"]
    filename: str
    url: str
    width: Optional[int] = None
    height: Optional[int] = None
    duration_sec: Optional[float] = None


class ViralMetaRequest(BaseModel):
    lines: list[SubtitleLine]
    api_key: Optional[str] = None
    model: Optional[str] = None
    video_title: Optional[str] = None


class ViralMetaResponse(BaseModel):
    hooks: list[str]
    caption: str
    hashtags: list[str]
    engine: str = "gemini"
    notice: str = ""


BatchItemStatus = Literal[
    "Queued",
    "Extracting",
    "Translating",
    "TTS",
    "Separating",
    "Rendering",
    "Done",
    "Error",
    "Cancelled",
]


class BatchStartRequest(BaseModel):
    video_ids: list[str]
    filenames: dict[str, str] = Field(default_factory=dict)
    whisper_language: Optional[str] = None
    whisper_model: Optional[str] = "tiny"
    api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    studio_mode: Literal["dubbing", "recap"] = "dubbing"
    default_voice: VoiceId = "km-KH-PisethNeural"
    rate_percent: int = Field(default=-5, ge=-50, le=100)
    pitch_hz: int = Field(default=0, ge=-30, le=30)
    auto_fit: bool = True
    burn_subtitles: bool = True
    auto_vocal_removal: bool = False
    original_volume: float = Field(default=0.0, ge=0.0, le=1.5)
    dubbed_volume: float = Field(default=1.0, ge=0.0, le=2.0)
    bgm_volume: float = Field(default=0.3, ge=0.0, le=1.5)
    editor: VideoEditorConfig = Field(default_factory=VideoEditorConfig)


class BatchEpisodeState(BaseModel):
    video_id: str
    filename: str
    status: BatchItemStatus = "Queued"
    detail: str = ""
    download_url: Optional[str] = None
    output_filename: Optional[str] = None
    error: Optional[str] = None


class BatchStatusResponse(BaseModel):
    batch_id: str
    status: Literal["running", "completed", "cancelled"] = "running"
    total: int
    completed: int
    failed: int
    export_dir: str
    items: list[BatchEpisodeState]


class BatchCancelRequest(BaseModel):
    batch_id: Optional[str] = None


class AudioSeparateRequest(BaseModel):
    video_id: str


class AudioSeparateResponse(BaseModel):
    video_id: str
    has_no_vocals: bool
    no_vocals_url: Optional[str] = None
    cached: bool = False
    notice: str = ""


class RenderRequest(BaseModel):
    video_id: str
    lines: list[SubtitleLine]
    editor: VideoEditorConfig = Field(default_factory=VideoEditorConfig)
    original_volume: float = Field(default=0.0, ge=0.0, le=1.5)
    dubbed_volume: float = Field(default=1.0, ge=0.0, le=2.0)
    bgm_volume: float = Field(default=0.3, ge=0.0, le=1.5)
    burn_subtitles: bool = True
    auto_vocal_removal: bool = False


class RenderResponse(BaseModel):
    render_id: str
    filename: str
    download_url: str
    duration_sec: float


class LicenseVerifyRequest(BaseModel):
    license_key: str
    device_id: Optional[str] = None


class LicenseStatusResponse(BaseModel):
    licensed: bool
    bypass: bool = False
    license_key: Optional[str] = None
    plan: Optional[str] = None
    status: str = "inactive"
    device_id: str
    expires_at: Optional[str] = None
    notice: str = ""
