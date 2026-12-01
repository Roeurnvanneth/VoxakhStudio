"""Utilities for SRT and styled ASS Karaoke subtitle file generation."""

import re

from app.models import SubtitleLine


def ms_to_srt(ms: int) -> str:
    """Convert milliseconds to SRT timestamp format HH:MM:SS,mmm."""
    ms = max(0, int(ms))
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def ms_to_ass(ms: int) -> str:
    """Convert milliseconds to ASS timestamp format H:MM:SS.cc."""
    ms = max(0, int(ms))
    cs_total = ms // 10
    hours, rem = divmod(cs_total, 360_000)
    minutes, rem = divmod(rem, 6_000)
    seconds, centis = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{seconds:02d}.{centis:02d}"


def _hex_to_ass_bgr(hex_color: str, alpha_hex: str = "00") -> str:
    """Convert #RRGGBB hex color into ASS &HAABBGGRR format."""
    cleaned = (hex_color or "").strip().lstrip("#")
    if len(cleaned) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", cleaned):
        return f"&H{alpha_hex}00D7FF"  # Default gold/yellow
    rr, gg, bb = cleaned[0:2], cleaned[2:4], cleaned[4:6]
    return f"&H{alpha_hex}{bb.upper()}{gg.upper()}{rr.upper()}"


def _escape_ass_text(text: str) -> str:
    return (
        text.replace("\\", r"\\")
        .replace("{", r"\{")
        .replace("}", r"\}")
        .replace("\r\n", r"\N")
        .replace("\r", r"\N")
        .replace("\n", r"\N")
    )


def _split_karaoke_chunks(text: str) -> list[str]:
    """Split text into natural word/syllable chunks for smooth ASS karaoke sweeps."""
    words = [w for w in re.split(r"(\s+)", text) if w]
    if len(words) >= 3:
        # Merge whitespace onto preceding token so ASS keeps spacing
        merged: list[str] = []
        for token in words:
            if token.isspace() and merged:
                merged[-1] += token
            elif not token.isspace():
                merged.append(token)
        if len(merged) >= 2:
            return merged

    # Khmer often omits spaces; split into ~5 even character chunks
    n = len(text)
    if n <= 4:
        return [text]
    chunk_count = min(6, max(3, n // 5))
    step = max(1, (n + chunk_count - 1) // chunk_count)
    return [text[i : i + step] for i in range(0, n, step)]


def build_srt_content(lines: list[SubtitleLine], speed_factor: float = 1.0) -> str:
    """Build standard SRT text from SubtitleLine items, scaled by video speed."""
    blocks: list[str] = []
    safe_speed = speed_factor if speed_factor > 0 else 1.0
    sorted_lines = sorted(lines, key=lambda item: (item.start_ms, item.end_ms, item.id))

    seq = 0
    for line in sorted_lines:
        raw_text = (line.khmer_text or line.original_text or "").strip()
        if not raw_text:
            continue
        text = re.sub(r"\r\n|\r", "\n", raw_text)
        text = re.sub(r"\n{2,}", "\n", text).strip()
        if not text:
            continue

        seq += 1
        start_ms = max(0, int(round(line.start_ms / safe_speed)))
        end_ms = max(start_ms + 200, int(round(line.end_ms / safe_speed)))
        blocks.append(f"{seq}\n{ms_to_srt(start_ms)} --> {ms_to_srt(end_ms)}\n{text}\n")

    return "\n".join(blocks)


def build_ass_karaoke_content(
    lines: list[SubtitleLine],
    speed_factor: float = 1.0,
    total_duration_ms: int = 300_000,
    play_res_x: int = 1080,
    play_res_y: int = 1920,
    top_title: str = "",
    top_title_color: str = "#FACC15",
    font_name: str = "Kantumruy Pro",
) -> str:
    """Build a styled 9:16 ASS file with Top Hook Title pill and Khmer Karaoke highlight."""
    safe_speed = speed_factor if speed_factor > 0 else 1.0
    sorted_lines = sorted(lines, key=lambda item: (item.start_ms, item.end_ms, item.id))
    pill_back = _hex_to_ass_bgr(top_title_color, alpha_hex="20")

    header = f"""[Script Info]
Title: VoxaKH Studio Pro 9:16
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
WrapStyle: 1
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Karaoke,{font_name},56,&H0000D7FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,340,1
Style: TopTitle,{font_name},62,&H00111111,&H00111111,&H00000000,{pill_back},-1,0,0,0,100,100,0,0,3,18,0,8,55,55,140,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []

    clean_title = (top_title or "").strip()
    if clean_title:
        scaled_dur = max(1000, int(round(total_duration_ms / safe_speed)) + 500)
        escaped_title = _escape_ass_text(clean_title)
        events.append(
            f"Dialogue: 2,0:00:00.00,{ms_to_ass(scaled_dur)},TopTitle,,0,0,0,,{escaped_title}"
        )

    for line in sorted_lines:
        raw_text = (line.khmer_text or line.original_text or "").strip()
        if not raw_text:
            continue
        single_line = re.sub(r"\s+", " ", raw_text).strip()
        if not single_line:
            continue

        start_ms = max(0, int(round(line.start_ms / safe_speed)))
        end_ms = max(start_ms + 250, int(round(line.end_ms / safe_speed)))
        total_cs = max(10, (end_ms - start_ms) // 10)

        chunks = _split_karaoke_chunks(single_line)
        per_cs = max(1, total_cs // len(chunks))
        remainder = max(0, total_cs - per_cs * len(chunks))

        karaoke_parts: list[str] = []
        for idx, chunk in enumerate(chunks):
            dur_cs = per_cs + (remainder if idx == len(chunks) - 1 else 0)
            karaoke_parts.append(f"{{\\kf{dur_cs}}}{_escape_ass_text(chunk)}")

        events.append(
            f"Dialogue: 1,{ms_to_ass(start_ms)},{ms_to_ass(end_ms)},Karaoke,,0,0,0,,{''.join(karaoke_parts)}"
        )

    return header + "\n".join(events) + "\n"
