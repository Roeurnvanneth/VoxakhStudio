"""Application configuration and storage directory management."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BASE_DIR / "storage"
UPLOAD_DIR = STORAGE_DIR / "uploads"
AUDIO_DIR = STORAGE_DIR / "audio"
SUBTITLE_DIR = STORAGE_DIR / "subtitles"
RENDER_DIR = STORAGE_DIR / "renders"
ASSET_DIR = STORAGE_DIR / "assets"
EXPORT_DIR = STORAGE_DIR / "exports"


class Settings(BaseSettings):
    """Environment-backed settings for VoxaKH Studio backend."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    whisper_model: str = "tiny"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    whisper_cpu_threads: int = 6
    dev_bypass_license: bool = True
    ffmpeg_path: str = ""
    ffprobe_path: str = ""
    supabase_project_ref: str = ""
    supabase_region: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_publishable_key: str = ""
    supabase_secret_key: str = ""
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()


def ensure_storage_dirs() -> None:
    """Create required media storage directories if they do not exist."""
    for directory in (
        STORAGE_DIR,
        UPLOAD_DIR,
        AUDIO_DIR,
        SUBTITLE_DIR,
        RENDER_DIR,
        ASSET_DIR,
        EXPORT_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
