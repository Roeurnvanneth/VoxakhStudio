import React, { useEffect, useRef, useState } from "react";
import {
  Play,
  Pause,
  Upload,
  EyeOff,
  Loader2,
  Move,
  Video,
} from "lucide-react";
import { msToClock } from "../utils/srtParser";

export default function VideoPreviewPanel({
  videoMeta,
  videoSrc,
  videoRef,
  currentTimeMs,
  isPlaying,
  onTogglePlay,
  onSeekMs,
  onUploadVideo,
  isUploading,
  editorConfig,
  brandingAssets,
  onChangeBlurBox,
  activeSubtitle,
  langMode,
}) {
  const isKh = langMode === "km";
  const fileInputRef = useRef(null);
  const stageRef = useRef(null);
  const [dragState, setDragState] = useState(null);

  const blur = editorConfig.blur_box;

  // Apply playback speed dynamically to video element
  useEffect(() => {
    if (videoRef.current) {
      videoRef.current.playbackRate = editorConfig.speed;
    }
  }, [editorConfig.speed, videoRef]);

  // Handle pointer drag/resize for the Blur Box overlay
  useEffect(() => {
    if (!dragState) return;

    const handleMove = (e) => {
      if (!stageRef.current) return;
      const rect = stageRef.current.getBoundingClientRect();
      if (!rect.width || !rect.height) return;

      const dxPct = ((e.clientX - dragState.startX) / rect.width) * 100;
      const dyPct = ((e.clientY - dragState.startY) / rect.height) * 100;

      if (dragState.mode === "move") {
        const nextX = Math.max(
          0,
          Math.min(100 - dragState.origW, dragState.origX + dxPct)
        );
        const nextY = Math.max(
          0,
          Math.min(100 - dragState.origH, dragState.origY + dyPct)
        );
        onChangeBlurBox({
          x_percent: Number(nextX.toFixed(1)),
          y_percent: Number(nextY.toFixed(1)),
        });
      } else if (dragState.mode === "resize") {
        const nextW = Math.max(
          8,
          Math.min(100 - dragState.origX, dragState.origW + dxPct)
        );
        const nextH = Math.max(
          4,
          Math.min(60, Math.min(100 - dragState.origY, dragState.origH + dyPct))
        );
        onChangeBlurBox({
          width_percent: Number(nextW.toFixed(1)),
          height_percent: Number(nextH.toFixed(1)),
        });
      }
    };

    const handleUp = () => setDragState(null);
    window.addEventListener("pointermove", handleMove);
    window.addEventListener("pointerup", handleUp);
    return () => {
      window.removeEventListener("pointermove", handleMove);
      window.removeEventListener("pointerup", handleUp);
    };
  }, [dragState, onChangeBlurBox]);

  const startDrag = (e, mode) => {
    e.stopPropagation();
    e.preventDefault();
    setDragState({
      mode,
      startX: e.clientX,
      startY: e.clientY,
      origX: blur.x_percent,
      origY: blur.y_percent,
      origW: blur.width_percent,
      origH: blur.height_percent,
    });
  };

  const durationMs = videoMeta?.duration_ms || 0;
  const videoFilterCss = `brightness(${editorConfig.brightness}) contrast(${editorConfig.contrast}) saturate(${editorConfig.saturation})`;
  const isVertical = editorConfig.aspect_ratio === "9:16";
  const wm = editorConfig.watermark;
  const logoUrl = wm?.enabled && brandingAssets?.logo?.url ? brandingAssets.logo.url : null;

  const wmPosClass =
    wm?.position === "top-left"
      ? "top-2 left-2"
      : wm?.position === "bottom-left"
      ? "bottom-2 left-2"
      : wm?.position === "bottom-right"
      ? "bottom-2 right-2"
      : "top-2 right-2";

  return (
    <section className="flex flex-col bg-studio-panel border border-studio-border rounded-xl overflow-hidden h-full">
      {/* Header */}
      <div className="px-3.5 py-2.5 border-b border-studio-border flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2">
          <Video className="w-4 h-4 text-studio-emerald" />
          <span className="text-sm font-semibold text-studio-text">
            {isKh ? "បង្អួចមើលវីដេអូ" : "Video Preview"}
          </span>
          <span className="text-[10px] px-1.5 py-0.5 rounded bg-studio-elevated border border-studio-border text-studio-muted">
            {isVertical ? "9:16 Reels" : "16:9"}
          </span>
          {videoMeta && (
            <span className="text-[11px] text-studio-muted truncate max-w-[160px]">
              {videoMeta.filename} ({videoMeta.width}×{videoMeta.height})
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept="video/mp4,video/*"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) onUploadVideo(file);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={isUploading}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-studio-emerald/15 text-studio-emerald border border-studio-emerald/40 hover:bg-studio-emerald/25 disabled:opacity-50 transition-colors"
          >
            {isUploading ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Upload className="w-3.5 h-3.5" />
            )}
            <span>
              {isUploading
                ? isKh
                  ? "កំពុងផ្ទុក MP4..."
                  : "Uploading MP4..."
                : isKh
                ? "បញ្ចូល MP4"
                : "Upload MP4"}
            </span>
          </button>
        </div>
      </div>

      {/* Video Stage */}
      <div className="flex-1 min-h-0 p-3 flex items-center justify-center bg-black/40">
        {videoSrc ? (
          <div
            className={`relative max-h-full max-w-full overflow-hidden rounded-lg bg-black select-none shadow-md flex items-center justify-center ${
              isVertical ? "h-full" : ""
            }`}
            style={{
              aspectRatio: isVertical
                ? "9 / 16"
                : videoMeta
                ? `${videoMeta.width} / ${videoMeta.height}`
                : "16 / 9",
            }}
          >
            {/* 9:16 Blurred Backdrop Layer */}
            {isVertical && (
              <div
                className="absolute inset-0 bg-gradient-to-b from-slate-900 via-slate-800/70 to-slate-950 backdrop-blur-2xl opacity-90 pointer-events-none"
              />
            )}

            {/* 9:16 Top Hook Title Overlay */}
            {isVertical && (editorConfig.top_title || "").trim() && (
              <div className="pointer-events-none absolute top-4 inset-x-3 z-20 flex justify-center">
                <div
                  style={{ backgroundColor: editorConfig.top_title_color || "#FACC15" }}
                  className="px-3 py-1 rounded-lg text-black font-bold text-xs text-center shadow-lg max-w-[92%] leading-snug"
                >
                  {editorConfig.top_title}
                </div>
              </div>
            )}

            <div
              ref={stageRef}
              className={`relative overflow-hidden ${isVertical ? "w-full" : "w-full h-full"}`}
              style={
                isVertical && videoMeta
                  ? { aspectRatio: `${videoMeta.width} / ${videoMeta.height}` }
                  : undefined
              }
            >
              <video
                ref={videoRef}
                src={videoSrc}
                onClick={onTogglePlay}
                className="w-full h-full object-contain cursor-pointer transition-[filter] duration-75"
                style={{
                  filter: videoFilterCss,
                  transform: `scale(${editorConfig.zoom})`,
                  transformOrigin: "center center",
                }}
              />

              {/* Draggable & Resizable Blur Box Overlay */}
              {blur.enabled && (
                <div
                  onPointerDown={(e) => startDrag(e, "move")}
                  style={{
                    left: `${blur.x_percent}%`,
                    top: `${blur.y_percent}%`,
                    width: `${blur.width_percent}%`,
                    height: `${blur.height_percent}%`,
                    backdropFilter:
                      blur.style === "dark_bar"
                        ? "blur(2px)"
                        : `blur(${Math.max(4, blur.blur_radius * 0.65)}px)`,
                    WebkitBackdropFilter:
                      blur.style === "dark_bar"
                        ? "blur(2px)"
                        : `blur(${Math.max(4, blur.blur_radius * 0.65)}px)`,
                  }}
                  className={`absolute border border-dashed border-studio-emerald/90 rounded-md cursor-move group flex items-center justify-center ${
                    blur.style === "dark_bar" ? "bg-black/85" : "bg-black/45"
                  }`}
                >
                  <span className="pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity text-[10px] px-1.5 py-0.5 rounded bg-black/70 text-studio-emerald flex items-center gap-1">
                    <Move className="w-3 h-3" />
                    {isKh ? "ប្រអប់ព្រិលអក្សរចិន" : "Blur Box"}
                  </span>

                  {/* Bottom-Right Resize Handle */}
                  <div
                    onPointerDown={(e) => startDrag(e, "resize")}
                    title="Drag to resize Blur Box"
                    className="absolute -bottom-1.5 -right-1.5 w-3.5 h-3.5 rounded-sm bg-studio-emerald border border-white cursor-nwse-resize shadow"
                  />
                </div>
              )}
            </div>

            {/* Watermark Overlay Preview */}
            {logoUrl && (
              <img
                src={logoUrl}
                alt="Watermark"
                style={{
                  width: `${wm.scale_percent || 14}%`,
                  opacity: wm.opacity ?? 0.85,
                }}
                className={`pointer-events-none absolute z-20 object-contain ${wmPosClass}`}
              />
            )}

            {/* Live Khmer Subtitle Overlay Preview */}
            {activeSubtitle && (
              <div
                className={`pointer-events-none absolute inset-x-4 flex justify-center z-20 ${
                  isVertical ? "bottom-10" : "bottom-3"
                }`}
              >
                <div
                  className={`px-3 py-1 rounded-lg bg-black/70 text-center text-sm md:text-base font-semibold leading-snug shadow-lg max-w-[92%] ${
                    isVertical ? "text-amber-300" : "text-white"
                  }`}
                >
                  {activeSubtitle.khmer_text || activeSubtitle.original_text}
                </div>
              </div>
            )}
          </div>
        ) : (
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={isUploading}
            className="w-full h-full min-h-[190px] border-2 border-dashed border-studio-border rounded-xl flex flex-col items-center justify-center gap-2 text-studio-muted hover:border-studio-emerald hover:text-studio-text disabled:opacity-60 transition-colors"
          >
            {isUploading ? (
              <Loader2 className="w-8 h-8 text-studio-emerald animate-spin" />
            ) : (
              <Upload className="w-8 h-8 text-studio-emerald/80" />
            )}
            <span className="text-sm font-medium">
              {isUploading
                ? isKh
                  ? "កំពុងផ្ទុក និងវិភាគវីដេអូ MP4..."
                  : "Uploading & inspecting MP4..."
                : isKh
                ? "ចុចដើម្បីជ្រើសរើសវីដេអូ MP4 រឿងភាគចិន/អង់គ្លេស"
                : "Click to upload a Chinese/English drama MP4"}
            </span>
            <span className="text-xs text-studio-muted">
              MP4, MOV, MKV supported
            </span>
          </button>
        )}
      </div>

      {/* Transport & Scrubber Bar */}
      <div className="px-3.5 py-2.5 border-t border-studio-border flex items-center gap-3 shrink-0">
        <button
          type="button"
          onClick={onTogglePlay}
          disabled={!videoSrc}
          className="w-8 h-8 rounded-xl flex items-center justify-center bg-studio-emerald text-white hover:bg-studio-emerald-hover disabled:opacity-40 transition-colors shrink-0"
        >
          {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4 ml-0.5" />}
        </button>

        <span className="text-xs font-mono text-studio-muted w-28 shrink-0">
          {msToClock(currentTimeMs)} / {msToClock(durationMs)}
        </span>

        <input
          type="range"
          min={0}
          max={Math.max(100, durationMs)}
          value={Math.min(currentTimeMs, durationMs)}
          disabled={!videoSrc}
          onChange={(e) => onSeekMs(Number(e.target.value))}
          className="studio-slider flex-1"
        />

        <button
          type="button"
          onClick={() => onChangeBlurBox({ enabled: !blur.enabled })}
          title="Toggle Subtitle Blur Box"
          className={`flex items-center gap-1 px-2.5 py-1 rounded-xl text-[11px] font-medium border transition-colors shrink-0 ${
            blur.enabled
              ? "bg-studio-emerald/15 text-studio-emerald border-studio-emerald/40"
              : "bg-studio-elevated text-studio-muted border-studio-border"
          }`}
        >
          <EyeOff className="w-3.5 h-3.5" />
          <span>{isKh ? "ព្រិលអក្សរ" : "Blur"}</span>
        </button>
      </div>
    </section>
  );
}
