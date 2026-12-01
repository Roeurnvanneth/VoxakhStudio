"""Video inspection, 9:16 vertical composition, watermark/intro/outro, and FFmpeg MP4 rendering."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from typing import Literal, Optional
import uuid
import wave

import numpy as np

from app.config import ASSET_DIR, AUDIO_DIR, RENDER_DIR, SUBTITLE_DIR, UPLOAD_DIR
from app.models import (
    AssetUploadResponse,
    BlurBoxConfig,
    RenderRequest,
    RenderResponse,
    SubtitleLine,
    VideoMetadata,
)
from app.services.ffmpeg_utils import (
    get_ffmpeg_path,
    get_ffprobe_path,
    subprocess_no_window_kwargs,
)
from app.services.srt_utils import build_ass_karaoke_content, build_srt_content
from app.services.whisper_service import find_video_file


SAMPLE_RATE = 44100
CHANNELS = 2


def _parse_fps(rate_str: str) -> float:
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        den_val = float(den)
        return round(float(num) / den_val, 3) if den_val else 30.0
    return round(float(rate_str), 3) if rate_str else 30.0


def _probe_stream_info(file_path: Path) -> dict:
    ffprobe = get_ffprobe_path()
    cmd = [
        ffprobe,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        **subprocess_no_window_kwargs(),
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {proc.stderr[-500:]}")
    return json.loads(proc.stdout)


def probe_video_metadata(video_id: str, video_path: Path, original_filename: str) -> VideoMetadata:
    """Inspect uploaded video using ffprobe and return structured metadata."""
    info = _probe_stream_info(video_path)
    streams = info.get("streams", [])
    fmt = info.get("format", {})

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video_stream:
        raise ValueError("Uploaded file does not contain a valid video stream.")

    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration_sec = float(fmt.get("duration") or video_stream.get("duration") or 0.0)
    width = int(video_stream.get("width") or 1280)
    height = int(video_stream.get("height") or 720)
    fps = _parse_fps(video_stream.get("r_frame_rate", "30/1"))

    return VideoMetadata(
        video_id=video_id,
        filename=original_filename,
        duration_ms=int(round(duration_sec * 1000)),
        duration_sec=round(duration_sec, 3),
        width=width,
        height=height,
        fps=fps,
        has_audio=audio_stream is not None,
        video_url=f"/media/uploads/{video_path.name}",
    )


async def save_uploaded_video(filename: str, content: bytes) -> VideoMetadata:
    """Persist uploaded MP4 and return its metadata."""
    video_id = uuid.uuid4().hex[:12]
    suffix = Path(filename).suffix.lower() or ".mp4"
    dest_path = UPLOAD_DIR / f"{video_id}{suffix}"
    dest_path.write_bytes(content)
    return probe_video_metadata(video_id, dest_path, filename)


async def save_uploaded_asset(
    asset_type: Literal["logo", "intro", "outro"],
    filename: str,
    content: bytes,
) -> AssetUploadResponse:
    """Persist a branding asset (logo PNG/JPG or intro/outro MP4) and probe dimensions."""
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    asset_id = uuid.uuid4().hex[:12]
    suffix = Path(filename).suffix.lower()
    if asset_type == "logo" and suffix not in (".png", ".jpg", ".jpeg", ".webp"):
        raise ValueError("Logo watermark must be a PNG, JPG, or WEBP image.")
    if asset_type in ("intro", "outro") and suffix not in (".mp4", ".mov", ".mkv", ".webm"):
        raise ValueError("Intro/Outro must be an MP4, MOV, MKV, or WEBM video.")

    dest_path = ASSET_DIR / f"{asset_id}{suffix}"
    dest_path.write_bytes(content)

    width: Optional[int] = None
    height: Optional[int] = None
    duration_sec: Optional[float] = None
    try:
        info = _probe_stream_info(dest_path)
        streams = info.get("streams", [])
        fmt = info.get("format", {})
        vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
        if not vstream:
            raise ValueError("Uploaded asset does not contain a valid image/video stream.")
        width = int(vstream.get("width") or 0) or None
        height = int(vstream.get("height") or 0) or None
        if asset_type in ("intro", "outro"):
            duration_sec = round(
                float(fmt.get("duration") or vstream.get("duration") or 0.0), 3
            )
    except Exception:
        dest_path.unlink(missing_ok=True)
        raise

    return AssetUploadResponse(
        asset_id=asset_id,
        asset_type=asset_type,
        filename=filename,
        url=f"/media/assets/{dest_path.name}",
        width=width,
        height=height,
        duration_sec=duration_sec,
    )


def find_asset_file(asset_id: str) -> Path:
    """Locate an uploaded branding asset by its asset_id prefix."""
    matches = list(ASSET_DIR.glob(f"{asset_id}.*"))
    if not matches:
        raise FileNotFoundError(f"Branding asset '{asset_id}' not found.")
    return matches[0]


def _decode_audio_to_pcm(audio_path: Path, speed_factor: float = 1.0) -> np.ndarray:
    """Decode an audio clip to 44.1kHz stereo int16 PCM, applying optional tempo scaling."""
    ffmpeg = get_ffmpeg_path()
    cmd = [ffmpeg, "-v", "error", "-i", str(audio_path)]
    if abs(speed_factor - 1.0) > 0.01:
        cmd.extend(["-filter:a", f"atempo={speed_factor:.4f}"])
    cmd.extend(["-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS), "-f", "s16le", "pipe:1"])

    proc = subprocess.run(
        cmd,
        capture_output=True,
        **subprocess_no_window_kwargs(),
    )
    if proc.returncode != 0 or not proc.stdout:
        return np.zeros((0, CHANNELS), dtype=np.int16)

    samples = np.frombuffer(proc.stdout, dtype=np.int16)
    usable = (len(samples) // CHANNELS) * CHANNELS
    return samples[:usable].reshape(-1, CHANNELS)


def _build_dubbed_master_wav(
    video_id: str,
    lines: list[SubtitleLine],
    total_duration_sec: float,
    video_speed: float,
    out_wav: Path,
) -> bool:
    """Mix all generated line TTS files onto a single timeline-accurate stereo WAV."""
    total_samples = max(1, int(round((total_duration_sec / video_speed) * SAMPLE_RATE)))
    mix_buffer = np.zeros((total_samples, CHANNELS), dtype=np.int32)

    valid_items: list[tuple[SubtitleLine, Path]] = []
    for line in sorted(lines, key=lambda item: item.start_ms):
        clip_path = AUDIO_DIR / video_id / f"line_{line.id}.mp3"
        if clip_path.exists() and clip_path.stat().st_size > 0:
            valid_items.append((line, clip_path))

    if not valid_items:
        return False

    def _decode_job(item: tuple[SubtitleLine, Path]) -> tuple[SubtitleLine, np.ndarray]:
        line_obj, path_obj = item
        return line_obj, _decode_audio_to_pcm(path_obj, speed_factor=video_speed)

    has_any_clip = False
    with ThreadPoolExecutor(max_workers=6) as pool:
        decoded_pairs = list(pool.map(_decode_job, valid_items))

    for line, pcm in decoded_pairs:
        if pcm.size == 0:
            continue
        start_sample = max(0, int(round(((line.start_ms / 1000.0) / video_speed) * SAMPLE_RATE)))
        if start_sample >= total_samples:
            continue
        end_sample = min(total_samples, start_sample + pcm.shape[0])
        copy_len = end_sample - start_sample
        if copy_len > 0:
            mix_buffer[start_sample:end_sample] += pcm[:copy_len].astype(np.int32)
            has_any_clip = True

    if not has_any_clip:
        return False

    clipped = np.clip(mix_buffer, -32768, 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(clipped.tobytes())

    return True


def _escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape file path for FFmpeg libass/subtitles filter across Windows & POSIX."""
    posix = path.resolve().as_posix()
    return posix.replace(":", r"\:").replace("'", r"\'")


def _normalize_eq_params(
    brightness: float, contrast: float, saturation: float
) -> tuple[float, float, float, bool]:
    """Map either ratio (1.0=100%) or percentage (100=100%) sliders to FFmpeg eq values."""
    b_offset = (brightness - 100.0) / 100.0 if brightness > 2.0 else (brightness - 1.0)
    c_val = contrast / 100.0 if contrast > 2.0 else contrast
    s_val = saturation / 100.0 if saturation > 2.0 else saturation

    b_offset = max(-1.0, min(1.0, round(b_offset, 3)))
    c_val = max(0.0, min(2.0, round(c_val, 3)))
    s_val = max(0.0, min(3.0, round(s_val, 3)))

    should_apply = (
        abs(b_offset) > 0.005
        or abs(c_val - 1.0) > 0.005
        or abs(s_val - 1.0) > 0.005
    )
    return b_offset, c_val, s_val, should_apply


def _build_blur_mask_graph(
    input_label: str,
    prefix_filters: list[str],
    blur: BlurBoxConfig,
    frame_w: int,
    frame_h: int,
) -> str:
    """Apply Blur / Dark Bar box on `[input_label]` sized `frame_w x frame_h`."""
    base_prefix = f"[{input_label}]{','.join(prefix_filters)}" if prefix_filters else f"[{input_label}]"
    if not blur.enabled:
        return base_prefix if prefix_filters else f"[{input_label}]null"

    bx = max(0, min(frame_w - 12, int(round((blur.x_percent / 100.0) * frame_w))))
    by = max(0, min(frame_h - 12, int(round((blur.y_percent / 100.0) * frame_h))))
    bw = max(12, min(frame_w - bx, int(round((blur.width_percent / 100.0) * frame_w))))
    bh = max(12, min(frame_h - by, int(round((blur.height_percent / 100.0) * frame_h))))
    bw = max(12, bw - (bw % 2))
    bh = max(12, bh - (bh % 2))

    sep = "," if prefix_filters else ""
    if blur.style == "dark_bar":
        return (
            f"{base_prefix}{sep}"
            f"drawbox=x={bx}:y={by}:w={bw}:h={bh}:color=black@0.85:t=fill"
        )

    requested_blur = max(2, min(40, blur.blur_radius))
    min_dim = min(bw, bh)
    luma_radius = max(1, min(requested_blur, (min_dim // 2) - 1))
    chroma_radius = max(1, min(requested_blur, (min_dim // 4) - 1))
    return (
        f"{base_prefix}{sep}split=2[v_main_b][v_crop_b];"
        f"[v_crop_b]crop={bw}:{bh}:{bx}:{by},"
        f"boxblur=luma_radius={luma_radius}:luma_power=2:chroma_radius={chroma_radius}:chroma_power=2,"
        f"drawbox=x=0:y=0:w=iw:h=ih:color=black@0.45:t=fill[v_blur_b];"
        f"[v_main_b][v_blur_b]overlay={bx}:{by}"
    )


def _concat_with_intro_outro(
    segments: list[Path],
    out_path: Path,
    canvas_w: int,
    canvas_h: int,
    target_fps: float,
) -> float:
    """Normalize resolution, fps, and stereo audio across segments and concatenate cleanly."""
    ffmpeg = get_ffmpeg_path()
    safe_fps = max(15.0, min(60.0, target_fps or 30.0))

    cmd = [ffmpeg, "-y"]
    filter_parts: list[str] = []
    concat_inputs: list[str] = []
    total_duration = 0.0

    for idx, seg_path in enumerate(segments):
        info = _probe_stream_info(seg_path)
        streams = info.get("streams", [])
        fmt = info.get("format", {})
        vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
        astream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        seg_dur = max(0.1, float(fmt.get("duration") or (vstream or {}).get("duration") or 1.0))
        total_duration += seg_dur

        cmd.extend(["-i", str(seg_path)])
        v_chain = (
            f"[{idx}:v]scale={canvas_w}:{canvas_h}:force_original_aspect_ratio=decrease,"
            f"pad={canvas_w}:{canvas_h}:(ow-iw)/2:(oh-ih)/2,setsar=1,"
            f"fps={safe_fps:.3f},format=yuv420p[vc{idx}]"
        )
        filter_parts.append(v_chain)

        if astream is not None:
            a_chain = (
                f"[{idx}:a]aresample={SAMPLE_RATE},"
                "aformat=sample_fmts=fltp:channel_layouts=stereo[ac{idx}]"
            ).format(idx=idx)
        else:
            a_chain = (
                f"anullsrc=channel_layout=stereo:sample_rate={SAMPLE_RATE}:d={seg_dur:.3f}[ac{idx}]"
            )
        filter_parts.append(a_chain)
        concat_inputs.append(f"[vc{idx}][ac{idx}]")

    filter_parts.append(
        "".join(concat_inputs) + f"concat=n={len(segments)}:v=1:a=1[v_cat][a_cat]"
    )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[v_cat]",
            "-map",
            "[a_cat]",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-threads",
            "0",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
    )

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        **subprocess_no_window_kwargs(),
    )
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg Intro/Outro concat failed: {proc.stderr[-800:]}")
    return round(total_duration, 2)


def render_final_mp4(req: RenderRequest) -> RenderResponse:
    """Combine video, 9:16 Reels framing, blur box, watermark, Khmer subtitles, audio, and intro/outro."""
    ffmpeg = get_ffmpeg_path()
    get_ffprobe_path()

    video_path = find_video_file(req.video_id)
    meta = probe_video_metadata(req.video_id, video_path, video_path.name)

    render_id = uuid.uuid4().hex[:10]
    out_filename = f"voxakh_{req.video_id}_{render_id}.mp4"
    out_path = RENDER_DIR / out_filename

    ed = req.editor
    speed = max(0.8, min(1.3, ed.speed))
    orig_even_w = max(16, meta.width - (meta.width % 2))
    orig_even_h = max(16, meta.height - (meta.height % 2))
    is_vertical = ed.aspect_ratio == "9:16"
    canvas_w = 1080 if is_vertical else orig_even_w
    canvas_h = 1920 if is_vertical else orig_even_h

    # Locate optional branding assets
    logo_path: Optional[Path] = None
    if ed.watermark.enabled and ed.watermark.asset_id:
        logo_path = find_asset_file(ed.watermark.asset_id)

    intro_path: Optional[Path] = (
        find_asset_file(ed.intro_asset_id) if ed.intro_asset_id else None
    )
    outro_path: Optional[Path] = (
        find_asset_file(ed.outro_asset_id) if ed.outro_asset_id else None
    )
    needs_concat = intro_path is not None or outro_path is not None
    main_target_path = (
        RENDER_DIR / f"voxakh_{req.video_id}_{render_id}_main.mp4"
        if needs_concat
        else out_path
    )

    # 1. Build base pre-filters (speed + eq only when non-neutral)
    base_steps: list[str] = []
    if abs(speed - 1.0) > 0.005:
        base_steps.append(f"setpts=PTS/{speed:.4f}")

    brightness_offset, contrast_val, saturation_val, apply_eq = _normalize_eq_params(
        ed.brightness, ed.contrast, ed.saturation
    )
    if apply_eq:
        base_steps.append(
            f"eq=brightness={brightness_offset:.3f}:contrast={contrast_val:.3f}:saturation={saturation_val:.3f}"
        )

    fg_steps: list[str] = []
    if ed.zoom > 1.005:
        fg_steps.append(
            f"scale=trunc(iw*{ed.zoom:.4f}/2)*2:trunc(ih*{ed.zoom:.4f}/2)*2,"
            f"crop={orig_even_w}:{orig_even_h}"
        )
    elif meta.width != orig_even_w or meta.height != orig_even_h:
        fg_steps.append(f"scale={orig_even_w}:{orig_even_h}")

    filter_parts: list[str] = []

    if is_vertical:
        # 9:16 TikTok / Reels: blurred 1080x1920 backdrop + centered crisp fg (with blur box)
        if base_steps:
            filter_parts.append(f"[0:v]{','.join(base_steps)},split=2[v_bg_src][v_fg_src]")
        else:
            filter_parts.append("[0:v]split=2[v_bg_src][v_fg_src]")

        filter_parts.append(
            "[v_bg_src]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,boxblur=25:5[v_bg]"
        )

        fg_mask_chain = _build_blur_mask_graph(
            "v_fg_src", fg_steps, ed.blur_box, orig_even_w, orig_even_h
        )
        filter_parts.append(
            f"{fg_mask_chain},scale=1080:1920:force_original_aspect_ratio=decrease,"
            "scale=trunc(iw/2)*2:trunc(ih/2)*2[v_fg]"
        )
        composed_expr = "[v_bg][v_fg]overlay=(W-w)/2:(H-h)/2"
        if logo_path is not None or req.burn_subtitles or (ed.top_title or "").strip():
            filter_parts.append(f"{composed_expr}[v_comp]")
            current_v_label = "v_comp"
        else:
            filter_parts.append(f"{composed_expr}[v_out]")
            current_v_label = "v_out"
    else:
        combined_steps = base_steps + fg_steps
        mask_expr = _build_blur_mask_graph(
            "0:v", combined_steps, ed.blur_box, orig_even_w, orig_even_h
        )
        if logo_path is not None or req.burn_subtitles:
            filter_parts.append(f"{mask_expr}[v_comp]")
            current_v_label = "v_comp"
        else:
            filter_parts.append(f"{mask_expr}[v_out]")
            current_v_label = "v_out"

    # Build FFmpeg inputs list: [0: video], [optional dubbed wav], [optional logo]
    dubbed_wav = AUDIO_DIR / f"{req.video_id}_{render_id}_dubbed.wav"
    try:
        has_dubbed = _build_dubbed_master_wav(
            video_id=req.video_id,
            lines=req.lines,
            total_duration_sec=meta.duration_sec,
            video_speed=speed,
            out_wav=dubbed_wav,
        )

        no_vocals_wav = None
        if req.auto_vocal_removal:
            no_vocals_wav = _find_demucs_no_vocals(req.video_id)
            if no_vocals_wav is None:
                try:
                    from app.services.audio_service import separate_vocals_demucs_sync

                    sep_res = separate_vocals_demucs_sync(req.video_id)
                    if sep_res.has_no_vocals:
                        no_vocals_wav = _find_demucs_no_vocals(req.video_id)
                except Exception:
                    no_vocals_wav = None

        cmd = [ffmpeg, "-y", "-i", str(video_path)]
        next_input_idx = 1
        use_shortest = False

        # Audio graph
        if no_vocals_wav is not None:
            bgm_idx = next_input_idx
            cmd.extend(["-i", str(no_vocals_wav)])
            next_input_idx += 1

            bgm_parts = []
            if abs(speed - 1.0) > 0.005:
                bgm_parts.append(f"atempo={speed:.4f}")
            bgm_parts.extend(
                [
                    f"aresample={SAMPLE_RATE}",
                    "aformat=sample_fmts=fltp:channel_layouts=stereo",
                    f"volume={req.bgm_volume:.3f}",
                ]
            )

            if has_dubbed:
                dub_idx = next_input_idx
                cmd.extend(["-i", str(dubbed_wav)])
                next_input_idx += 1
                filter_parts.append(f"[{bgm_idx}:a]" + ",".join(bgm_parts) + "[a_bgm]")
                filter_parts.append(
                    f"[{dub_idx}:a]aresample={SAMPLE_RATE},"
                    "aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"volume={req.dubbed_volume:.3f}[a_dub]"
                )
                filter_parts.append(
                    "[a_bgm][a_dub]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a_out]"
                )
            else:
                filter_parts.append(f"[{bgm_idx}:a]" + ",".join(bgm_parts) + "[a_out]")
            audio_map = "[a_out]"
            use_shortest = True
        elif req.original_volume <= 0.001:
            if has_dubbed:
                dub_idx = next_input_idx
                cmd.extend(["-i", str(dubbed_wav)])
                next_input_idx += 1
                filter_parts.append(
                    f"[{dub_idx}:a]aresample={SAMPLE_RATE},"
                    "aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"volume={req.dubbed_volume:.3f}[a_out]"
                )
                audio_map = "[a_out]"
                use_shortest = True
            else:
                audio_map = None
        elif has_dubbed:
            dub_idx = next_input_idx
            cmd.extend(["-i", str(dubbed_wav)])
            next_input_idx += 1
            if meta.has_audio:
                orig_parts = []
                if abs(speed - 1.0) > 0.005:
                    orig_parts.append(f"atempo={speed:.4f}")
                orig_parts.extend(
                    [
                        f"aresample={SAMPLE_RATE}",
                        "aformat=sample_fmts=fltp:channel_layouts=stereo",
                        f"volume={req.original_volume:.3f}",
                    ]
                )
                orig_chain = "[0:a]" + ",".join(orig_parts) + "[a_orig]"
                dub_chain = (
                    f"[{dub_idx}:a]aresample={SAMPLE_RATE},"
                    "aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"volume={req.dubbed_volume:.3f}[a_dub]"
                )
                mix_chain = "[a_orig][a_dub]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a_out]"
                filter_parts.extend([orig_chain, dub_chain, mix_chain])
            else:
                filter_parts.append(f"[{dub_idx}:a]volume={req.dubbed_volume:.3f}[a_out]")
                use_shortest = True
            audio_map = "[a_out]"
        elif meta.has_audio:
            orig_parts = []
            if abs(speed - 1.0) > 0.005:
                orig_parts.append(f"atempo={speed:.4f}")
            orig_parts.append(f"volume={req.original_volume:.3f}")
            filter_parts.append("[0:a]" + ",".join(orig_parts) + "[a_out]")
            audio_map = "[a_out]"
        else:
            audio_map = None

        # Watermark overlay (before subtitles or final output)
        sub_file_path: Optional[Path] = None
        has_sub_text = any((l.khmer_text or l.original_text or "").strip() for l in req.lines)
        has_top_title = is_vertical and bool((ed.top_title or "").strip())
        will_burn_ass_or_srt = (req.burn_subtitles and has_sub_text) or has_top_title

        if logo_path is not None and current_v_label != "v_out":
            wm_idx = next_input_idx
            cmd.extend(["-i", str(logo_path)])
            next_input_idx += 1

            wm_w = max(24, int(round(canvas_w * (ed.watermark.scale_percent / 100.0))))
            wm_w -= wm_w % 2
            alpha = max(0.2, min(1.0, ed.watermark.opacity))
            pos_map = {
                "top-left": "28:28",
                "top-right": "W-w-28:28",
                "bottom-left": "28:H-h-28",
                "bottom-right": "W-w-28:H-h-28",
            }
            overlay_xy = pos_map.get(ed.watermark.position, "W-w-28:28")
            next_v = "v_wm" if will_burn_ass_or_srt else "v_out"
            filter_parts.append(
                f"[{wm_idx}:v]format=rgba,colorchannelmixer=aa={alpha:.2f},scale={wm_w}:-2[wm_s];"
                f"[{current_v_label}][wm_s]overlay={overlay_xy}[{next_v}]"
            )
            current_v_label = next_v

        # Burn styled ASS Karaoke + Top Title (9:16) OR SRT (16:9)
        if current_v_label != "v_out":
            if is_vertical and will_burn_ass_or_srt:
                ass_content = build_ass_karaoke_content(
                    lines=req.lines if req.burn_subtitles else [],
                    speed_factor=speed,
                    total_duration_ms=meta.duration_ms,
                    play_res_x=1080,
                    play_res_y=1920,
                    top_title=ed.top_title,
                    top_title_color=ed.top_title_color,
                    font_name="Kantumruy Pro",
                )
                sub_file_path = SUBTITLE_DIR / f"{req.video_id}_{render_id}.ass"
                sub_file_path.write_text(ass_content, encoding="utf-8")
                escaped_ass = _escape_ffmpeg_filter_path(sub_file_path)
                filter_parts.append(
                    f"[{current_v_label}]subtitles='{escaped_ass}'[v_out]"
                )
            elif req.burn_subtitles and has_sub_text:
                srt_content = build_srt_content(req.lines, speed_factor=speed)
                sub_file_path = SUBTITLE_DIR / f"{req.video_id}_{render_id}.srt"
                sub_file_path.write_text(srt_content, encoding="utf-8")
                escaped_srt = _escape_ffmpeg_filter_path(sub_file_path)
                style = (
                    "FontName=Kantumruy Pro,FontSize=20,PrimaryColour=&H00FFFFFF,"
                    "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,"
                    "Alignment=2,MarginV=35"
                )
                filter_parts.append(
                    f"[{current_v_label}]subtitles='{escaped_srt}':force_style='{style}'[v_out]"
                )
            else:
                filter_parts.append(f"[{current_v_label}]null[v_out]")

        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[v_out]"])
        if audio_map:
            cmd.extend(["-map", audio_map, "-c:a", "aac", "-b:a", "192k"])
            if use_shortest:
                cmd.append("-shortest")

        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-threads",
                "0",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(main_target_path),
            ]
        )

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            **subprocess_no_window_kwargs(),
        )
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg render failed: {proc.stderr[-800:]}")

        final_duration_sec = round(meta.duration_sec / speed, 2)
        if needs_concat:
            segments: list[Path] = []
            if intro_path is not None:
                segments.append(intro_path)
            segments.append(main_target_path)
            if outro_path is not None:
                segments.append(outro_path)
            final_duration_sec = _concat_with_intro_outro(
                segments, out_path, canvas_w, canvas_h, meta.fps
            )
    finally:
        dubbed_wav.unlink(missing_ok=True)
        if needs_concat and main_target_path.exists():
            main_target_path.unlink(missing_ok=True)

    return RenderResponse(
        render_id=render_id,
        filename=out_filename,
        download_url=f"/media/renders/{out_filename}",
        duration_sec=final_duration_sec,
    )


def _find_demucs_no_vocals(video_id: str) -> Optional[Path]:
    """Locate Demucs instrumental/BGM track (`no_vocals.wav`) if generated."""
    candidates = [
        AUDIO_DIR / video_id / "no_vocals.wav",
        AUDIO_DIR / f"{video_id}_no_vocals.wav",
    ]
    for path in candidates:
        if path.exists() and path.stat().st_size > 44:
            return path
    return None
