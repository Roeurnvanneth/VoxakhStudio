"""Windows-friendly FFmpeg and ffprobe executable discovery helpers."""

from functools import lru_cache
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Optional


def subprocess_no_window_kwargs() -> dict:
    """Return subprocess keyword args that suppress console popups on Windows."""
    if sys.platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


def _read_windows_registry_paths() -> list[str]:
    """Read User and Machine PATH entries from Windows Registry if available."""
    if sys.platform != "win32":
        return []

    dirs: list[str] = []
    try:
        import winreg

        locations = [
            (winreg.HKEY_CURRENT_USER, r"Environment"),
            (
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
            ),
        ]
        for hive, subkey in locations:
            try:
                with winreg.OpenKey(hive, subkey) as key:
                    raw_path, _ = winreg.QueryValueEx(key, "Path")
                    if isinstance(raw_path, str):
                        for entry in raw_path.split(os.pathsep):
                            expanded = os.path.expandvars(entry.strip())
                            if expanded:
                                dirs.append(expanded)
            except OSError:
                continue
    except Exception:
        return []
    return dirs


def _common_windows_dirs() -> list[Path]:
    """Common installation directories for FFmpeg on Windows."""
    candidates: list[Path] = []
    local_app = os.environ.get("LOCALAPPDATA", "")
    user_profile = os.environ.get("USERPROFILE", "")
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")

    static_dirs = [
        Path(r"C:\ffmpeg\bin"),
        Path(program_files) / "ffmpeg" / "bin",
        Path(r"C:\ProgramData\chocolatey\bin"),
    ]
    if local_app:
        static_dirs.append(Path(local_app) / "Microsoft" / "WinGet" / "Links")
    if user_profile:
        static_dirs.append(Path(user_profile) / "scoop" / "shims")

    candidates.extend(static_dirs)

    # Also scan C:\ffmpeg\*\bin (e.g., C:\ffmpeg\ffmpeg-9.1-essentials_build\bin)
    ffmpeg_root = Path(r"C:\ffmpeg")
    if ffmpeg_root.is_dir():
        for child in ffmpeg_root.iterdir():
            if child.is_dir():
                bin_dir = child / "bin"
                if bin_dir.is_dir():
                    candidates.append(bin_dir)

    return candidates


def _find_executable(binary_name: str, env_override: Optional[str] = None) -> str:
    """Locate ffmpeg or ffprobe cleanly across PATH, Windows registry, and common paths."""
    if env_override:
        override_path = Path(env_override)
        if override_path.is_file():
            return str(override_path)

    direct = shutil.which(binary_name)
    if direct:
        return direct

    exe_name = f"{binary_name}.exe" if sys.platform == "win32" else binary_name

    # Check Windows Registry PATH entries (covers shells started without User PATH)
    for raw_dir in _read_windows_registry_paths():
        candidate = Path(raw_dir) / exe_name
        if candidate.is_file():
            return str(candidate)

    # Check common Windows install locations
    if sys.platform == "win32":
        for folder in _common_windows_dirs():
            candidate = folder / exe_name
            if candidate.is_file():
                return str(candidate)

    raise RuntimeError(
        f"'{binary_name}' executable was not found. Please install FFmpeg and add its "
        "bin folder to Windows PATH (or set FFMPEG_PATH / FFPROBE_PATH in backend/.env)."
    )


@lru_cache(maxsize=1)
def get_ffmpeg_path() -> str:
    """Return resolved path to the ffmpeg executable."""
    from app.config import settings

    override = (settings.ffmpeg_path or os.environ.get("FFMPEG_PATH") or "").strip() or None
    return _find_executable("ffmpeg", override)


@lru_cache(maxsize=1)
def get_ffprobe_path() -> str:
    """Return resolved path to the ffprobe executable."""
    from app.config import settings

    override = (settings.ffprobe_path or os.environ.get("FFPROBE_PATH") or "").strip() or None
    return _find_executable("ffprobe", override)
