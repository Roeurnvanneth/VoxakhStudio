import React, { useRef } from "react";
import {
  SlidersHorizontal,
  RotateCcw,
  EyeOff,
  Smartphone,
  Monitor,
  Image as ImageIcon,
  Film,
  X,
  Loader2,
} from "lucide-react";

function SliderRow({ label, value, min, max, step, displayValue, onChange }) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="text-studio-muted">{label}</span>
        <span className="font-mono font-medium text-studio-text">
          {displayValue}
        </span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="studio-slider w-full"
      />
    </div>
  );
}

const TITLE_COLORS = [
  { label: "Gold", hex: "#FACC15" },
  { label: "Emerald", hex: "#10B981" },
  { label: "Coral", hex: "#FB7185" },
  { label: "White", hex: "#FFFFFF" },
];

export default function VideoEditorPanel({
  editorConfig,
  onChangeEditor,
  onChangeBlurBox,
  onChangeWatermark,
  onUploadAsset,
  onClearAsset,
  brandingAssets,
  uploadingAssetType,
  onResetEditor,
  langMode,
}) {
  const isKh = langMode === "km";
  const blur = editorConfig.blur_box;
  const wm = editorConfig.watermark || {
    enabled: false,
    asset_id: null,
    position: "top-right",
    scale_percent: 14.0,
    opacity: 0.85,
  };

  const logoInputRef = useRef(null);
  const introInputRef = useRef(null);
  const outroInputRef = useRef(null);

  return (
    <section className="flex flex-col bg-studio-panel border border-studio-border rounded-xl overflow-hidden h-full">
      {/* Header */}
      <div className="px-3.5 py-2.5 border-b border-studio-border flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="w-4 h-4 text-studio-blue" />
          <span className="text-sm font-semibold text-studio-text">
            {isKh
              ? "កែសម្រួលវីដេអូ & ម៉ាកយីហោ (Pro)"
              : "Video, 9:16 & Branding Editor"}
          </span>
        </div>
        <button
          type="button"
          onClick={onResetEditor}
          className="flex items-center gap-1 px-2.5 py-1 rounded-xl text-xs text-studio-muted hover:text-studio-text bg-studio-elevated border border-studio-border transition-colors"
        >
          <RotateCcw className="w-3 h-3" />
          <span>{isKh ? "កំណត់ឡើងវិញ" : "Reset"}</span>
        </button>
      </div>

      {/* Controls */}
      <div className="flex-1 overflow-y-auto p-3.5 space-y-4">
        {/* Phase 3A: Aspect Ratio Mode (16:9 vs 9:16 TikTok/Reels) */}
        <div className="space-y-2.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-studio-muted">
            {isKh ? "ទំហំវីដេអូ (Aspect Ratio Mode)" : "Aspect Ratio Mode"}
          </p>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => onChangeEditor({ aspect_ratio: "16:9" })}
              className={`flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl text-xs font-medium border transition-colors ${
                editorConfig.aspect_ratio !== "9:16"
                  ? "bg-studio-emerald/15 border-studio-emerald text-studio-emerald"
                  : "bg-studio-elevated border-studio-border text-studio-muted hover:text-studio-text"
              }`}
            >
              <Monitor className="w-3.5 h-3.5" />
              <span>{isKh ? "16:9 ដើម" : "16:9 Original"}</span>
            </button>
            <button
              type="button"
              onClick={() => onChangeEditor({ aspect_ratio: "9:16" })}
              className={`flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl text-xs font-medium border transition-colors ${
                editorConfig.aspect_ratio === "9:16"
                  ? "bg-studio-blue/20 border-studio-blue text-studio-blue"
                  : "bg-studio-elevated border-studio-border text-studio-muted hover:text-studio-text"
              }`}
            >
              <Smartphone className="w-3.5 h-3.5" />
              <span>{isKh ? "9:16 TikTok/Reels" : "9:16 TikTok / Reels"}</span>
            </button>
          </div>

          {editorConfig.aspect_ratio === "9:16" && (
            <div className="p-2.5 rounded-xl bg-studio-elevated border border-studio-border space-y-2">
              <div className="flex items-center justify-between gap-2">
                <label className="text-xs font-medium text-studio-text">
                  {isKh ? "ចំណងជើងកំពូល (Top Hook Title)" : "Top Hook Title (9:16)"}
                </label>
                <div className="flex items-center gap-1">
                  {TITLE_COLORS.map((c) => (
                    <button
                      key={c.hex}
                      type="button"
                      title={c.label}
                      onClick={() => onChangeEditor({ top_title_color: c.hex })}
                      style={{ backgroundColor: c.hex }}
                      className={`w-4 h-4 rounded-full border ${
                        (editorConfig.top_title_color || "#FACC15") === c.hex
                          ? "border-white scale-110"
                          : "border-black/40 opacity-70"
                      }`}
                    />
                  ))}
                </div>
              </div>
              <input
                type="text"
                value={editorConfig.top_title || ""}
                onChange={(e) => onChangeEditor({ top_title: e.target.value })}
                placeholder={
                  isKh
                    ? "ឧ. ភាគទី១៖ បែកគ្នា ៣ ឆ្នាំទើបដឹងការពិត..."
                    : "e.g. EP 1: Shocking truth after 3 years..."
                }
                className="w-full px-2.5 py-1.5 rounded-lg text-xs font-khmer bg-[var(--input-bg)] border border-studio-border text-studio-text focus:outline-none focus:border-studio-blue"
              />
              <p className="text-[10px] text-studio-muted">
                {isKh
                  ? "នាំចេញ 1080×1920 ជាមួយផ្ទៃព្រិល + ចំណងជើង + អក្សរ Karaoke ពណ៌មាស"
                  : "Exports 1080×1920 blurred backdrop + centered video + gold ASS Karaoke subtitles."}
              </p>
            </div>
          )}
        </div>

        {/* Color, Zoom & Speed */}
        <div className="pt-3 border-t border-studio-border space-y-3">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-studio-muted">
            {isKh ? "ពណ៌ និងល្បឿន (Anti-Copyright)" : "Color, Zoom & Speed"}
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3">
            <SliderRow
              label={isKh ? "ពន្លឺ (Brightness)" : "Brightness"}
              value={editorConfig.brightness}
              min={0.6}
              max={1.4}
              step={0.02}
              displayValue={`${Math.round(editorConfig.brightness * 100)}%`}
              onChange={(v) => onChangeEditor({ brightness: v })}
            />
            <SliderRow
              label={isKh ? "កម្រិតពណ៌ច្បាស់ (Contrast)" : "Contrast"}
              value={editorConfig.contrast}
              min={0.6}
              max={1.4}
              step={0.02}
              displayValue={`${Math.round(editorConfig.contrast * 100)}%`}
              onChange={(v) => onChangeEditor({ contrast: v })}
            />
            <SliderRow
              label={isKh ? "ភាពឆ្អែតពណ៌ (Saturation)" : "Saturation"}
              value={editorConfig.saturation}
              min={0.0}
              max={1.8}
              step={0.05}
              displayValue={`${Math.round(editorConfig.saturation * 100)}%`}
              onChange={(v) => onChangeEditor({ saturation: v })}
            />
            <SliderRow
              label={isKh ? "ពង្រីករូបភាព (Zoom)" : "Zoom / Scale"}
              value={editorConfig.zoom}
              min={1.0}
              max={1.3}
              step={0.01}
              displayValue={`${editorConfig.zoom.toFixed(2)}x`}
              onChange={(v) => onChangeEditor({ zoom: v })}
            />
            <SliderRow
              label={isKh ? "ល្បឿនវីដេអូ (Speed)" : "Video Speed"}
              value={editorConfig.speed}
              min={0.85}
              max={1.25}
              step={0.01}
              displayValue={`${editorConfig.speed.toFixed(2)}x`}
              onChange={(v) => onChangeEditor({ speed: v })}
            />
          </div>
        </div>

        {/* Blur Box Section */}
        <div className="pt-3 border-t border-studio-border space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <EyeOff className="w-3.5 h-3.5 text-studio-emerald" />
              <p className="text-[11px] font-semibold uppercase tracking-wider text-studio-muted">
                {isKh
                  ? "ប្រអប់ព្រិលបិទអក្សរចិន (Blur Box)"
                  : "Subtitle Blur Box"}
              </p>
            </div>
            <label className="flex items-center gap-2 text-xs cursor-pointer">
              <input
                type="checkbox"
                checked={blur.enabled}
                onChange={(e) => onChangeBlurBox({ enabled: e.target.checked })}
                className="accent-emerald-500 rounded"
              />
              <span className="text-studio-text">
                {isKh ? "បើកដំណើរការ" : "Enabled"}
              </span>
            </label>
          </div>

          <div
            className={`grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3 ${
              !blur.enabled ? "opacity-45 pointer-events-none" : ""
            }`}
          >
            <div className="sm:col-span-2 flex items-center justify-between gap-3">
              <span className="text-xs text-studio-muted">
                {isKh ? "រចនាប័ទ្មប្រអប់បិទអក្សរ" : "Box Style"}
              </span>
              <select
                value={blur.style || "blur"}
                onChange={(e) => onChangeBlurBox({ style: e.target.value })}
                className="px-2.5 py-1.5 rounded-xl text-xs bg-[var(--input-bg)] border border-studio-border text-studio-text focus:outline-none focus:border-studio-emerald"
              >
                <option value="blur">
                  {isKh ? "ព្រិលស្រអាប់ (Blur)" : "Blur (Frosted Blur)"}
                </option>
                <option value="dark_bar">
                  {isKh ? "របារខ្មៅ (Dark Bar)" : "Dark Bar (black@0.85)"}
                </option>
              </select>
            </div>
            <SliderRow
              label={isKh ? "ទីតាំងផ្ដេក (X %)" : "Position X"}
              value={blur.x_percent}
              min={0}
              max={90}
              step={0.5}
              displayValue={`${blur.x_percent.toFixed(1)}%`}
              onChange={(v) => onChangeBlurBox({ x_percent: v })}
            />
            <SliderRow
              label={isKh ? "ទីតាំងបញ្ឈរ (Y %)" : "Position Y"}
              value={blur.y_percent}
              min={0}
              max={95}
              step={0.5}
              displayValue={`${blur.y_percent.toFixed(1)}%`}
              onChange={(v) => onChangeBlurBox({ y_percent: v })}
            />
            <SliderRow
              label={isKh ? "ទទឹង (Width %)" : "Box Width"}
              value={blur.width_percent}
              min={10}
              max={100}
              step={0.5}
              displayValue={`${blur.width_percent.toFixed(1)}%`}
              onChange={(v) => onChangeBlurBox({ width_percent: v })}
            />
            <SliderRow
              label={isKh ? "កម្ពស់ (Height %)" : "Box Height"}
              value={blur.height_percent}
              min={4}
              max={40}
              step={0.5}
              displayValue={`${blur.height_percent.toFixed(1)}%`}
              onChange={(v) => onChangeBlurBox({ height_percent: v })}
            />
            <div className="sm:col-span-2">
              <SliderRow
                label={isKh ? "កម្រិតព្រិល (Blur Strength)" : "Blur Intensity"}
                value={blur.blur_radius}
                min={4}
                max={36}
                step={1}
                displayValue={`${blur.blur_radius}px`}
                onChange={(v) => onChangeBlurBox({ blur_radius: v })}
              />
            </div>
          </div>
        </div>

        {/* Phase 3A: Branding, Logo Watermark & Intro/Outro */}
        <div className="pt-3 border-t border-studio-border space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <ImageIcon className="w-3.5 h-3.5 text-studio-blue" />
              <p className="text-[11px] font-semibold uppercase tracking-wider text-studio-muted">
                {isKh
                  ? "ម៉ាកយីហោ ឡូហ្គោ & Intro/Outro"
                  : "Branding, Watermark & Intro/Outro"}
              </p>
            </div>
            <label className="flex items-center gap-2 text-xs cursor-pointer">
              <input
                type="checkbox"
                checked={Boolean(wm.enabled)}
                disabled={!brandingAssets?.logo}
                onChange={(e) => onChangeWatermark({ enabled: e.target.checked })}
                className="accent-emerald-500 rounded"
              />
              <span className="text-studio-text">
                {isKh ? "បង្ហាញឡូហ្គោ" : "Show Logo"}
              </span>
            </label>
          </div>

          {/* Logo Upload */}
          <input
            ref={logoInputRef}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) onUploadAsset("logo", file);
              e.target.value = "";
            }}
          />
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => logoInputRef.current?.click()}
              disabled={uploadingAssetType === "logo"}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text hover:border-studio-blue disabled:opacity-50"
            >
              {uploadingAssetType === "logo" ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <ImageIcon className="w-3.5 h-3.5 text-studio-blue" />
              )}
              <span>
                {brandingAssets?.logo
                  ? brandingAssets.logo.filename
                  : isKh
                  ? "បញ្ចូលឡូហ្គោ (PNG/JPG)"
                  : "Upload Logo (PNG/JPG)"}
              </span>
            </button>
            {brandingAssets?.logo && (
              <button
                type="button"
                onClick={() => onClearAsset("logo")}
                title="Remove logo"
                className="p-1 text-studio-muted hover:text-red-400"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          {brandingAssets?.logo && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-2.5 p-2.5 rounded-xl bg-studio-elevated border border-studio-border">
              <div className="sm:col-span-2 flex items-center justify-between gap-2">
                <span className="text-xs text-studio-muted">
                  {isKh ? "ទីតាំងឡូហ្គោ" : "Position"}
                </span>
                <select
                  value={wm.position || "top-right"}
                  onChange={(e) => onChangeWatermark({ position: e.target.value })}
                  className="px-2.5 py-1 rounded-lg text-xs bg-[var(--input-bg)] border border-studio-border text-studio-text"
                >
                  <option value="top-left">Top-Left</option>
                  <option value="top-right">Top-Right</option>
                  <option value="bottom-left">Bottom-Left</option>
                  <option value="bottom-right">Bottom-Right</option>
                </select>
              </div>
              <SliderRow
                label={isKh ? "ទំហំ (%)" : "Scale"}
                value={wm.scale_percent}
                min={5}
                max={30}
                step={1}
                displayValue={`${wm.scale_percent}%`}
                onChange={(v) => onChangeWatermark({ scale_percent: v })}
              />
              <SliderRow
                label={isKh ? "ភាពថ្លា (Opacity)" : "Opacity"}
                value={wm.opacity}
                min={0.2}
                max={1.0}
                step={0.05}
                displayValue={`${Math.round(wm.opacity * 100)}%`}
                onChange={(v) => onChangeWatermark({ opacity: v })}
              />
            </div>
          )}

          {/* Intro & Outro MP4 Upload Slots */}
          <input
            ref={introInputRef}
            type="file"
            accept="video/mp4,video/*"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) onUploadAsset("intro", file);
              e.target.value = "";
            }}
          />
          <input
            ref={outroInputRef}
            type="file"
            accept="video/mp4,video/*"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) onUploadAsset("outro", file);
              e.target.value = "";
            }}
          />
          <div className="grid grid-cols-2 gap-2">
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => introInputRef.current?.click()}
                disabled={uploadingAssetType === "intro"}
                className="flex-1 flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs bg-studio-elevated border border-studio-border text-studio-text hover:border-studio-emerald truncate"
              >
                {uploadingAssetType === "intro" ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />
                ) : (
                  <Film className="w-3.5 h-3.5 text-studio-emerald shrink-0" />
                )}
                <span className="truncate">
                  {brandingAssets?.intro
                    ? `Intro: ${brandingAssets.intro.filename}`
                    : isKh
                    ? "+ បញ្ចូល Intro MP4"
                    : "+ Intro MP4"}
                </span>
              </button>
              {brandingAssets?.intro && (
                <button
                  type="button"
                  onClick={() => onClearAsset("intro")}
                  className="p-1 text-studio-muted hover:text-red-400"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>

            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => outroInputRef.current?.click()}
                disabled={uploadingAssetType === "outro"}
                className="flex-1 flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs bg-studio-elevated border border-studio-border text-studio-text hover:border-studio-emerald truncate"
              >
                {uploadingAssetType === "outro" ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />
                ) : (
                  <Film className="w-3.5 h-3.5 text-studio-blue shrink-0" />
                )}
                <span className="truncate">
                  {brandingAssets?.outro
                    ? `Outro: ${brandingAssets.outro.filename}`
                    : isKh
                    ? "+ បញ្ចូល Outro MP4"
                    : "+ Outro MP4"}
                </span>
              </button>
              {brandingAssets?.outro && (
                <button
                  type="button"
                  onClick={() => onClearAsset("outro")}
                  className="p-1 text-studio-muted hover:text-red-400"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
