import React from "react";
import { Mic2, Volume2, CheckCheck, AudioWaveform, Loader2 } from "lucide-react";

function TuningSlider({ label, value, min, max, step, displayValue, onChange }) {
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

export default function VoiceTuningPanel({
  voiceConfig,
  onChangeVoiceConfig,
  onApplyDefaultVoiceToAll,
  onToggleVocalRemoval,
  isSeparatingAudio,
  hasNoVocals,
  hasVideo,
  langMode,
}) {
  const isKh = langMode === "km";

  return (
    <section className="flex flex-col bg-studio-panel border border-studio-border rounded-xl overflow-hidden h-full">
      {/* Header */}
      <div className="px-3.5 py-2.5 border-b border-studio-border flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2">
          <Mic2 className="w-4 h-4 text-studio-emerald" />
          <span className="text-sm font-semibold text-studio-text">
            {isKh ? "ការកំណត់សំឡេង និងកម្រិតឮ" : "Voice & Audio Tuning"}
          </span>
        </div>
      </div>

      {/* Controls */}
      <div className="flex-1 overflow-y-auto p-3.5 space-y-4">
        {/* Default Voice */}
        <div className="space-y-1.5">
          <label className="block text-xs text-studio-muted">
            {isKh ? "សំឡេងលំនាំដើម (Default Voice)" : "Default Khmer Voice"}
          </label>
          <div className="flex items-center gap-2">
            <select
              value={voiceConfig.defaultVoice}
              onChange={(e) =>
                onChangeVoiceConfig({ defaultVoice: e.target.value })
              }
              className="flex-1 px-2.5 py-2 rounded-xl text-xs bg-[var(--input-bg)] border border-studio-border text-studio-text focus:outline-none focus:border-studio-emerald"
            >
              <option value="km-KH-PisethNeural">
                km-KH-PisethNeural (Male - ប្រុស)
              </option>
              <option value="km-KH-SreymomNeural">
                km-KH-SreymomNeural (Female - ស្រី)
              </option>
            </select>
            <button
              type="button"
              onClick={onApplyDefaultVoiceToAll}
              title="Apply selected default voice to all subtitle lines"
              className="flex items-center gap-1 px-2.5 py-2 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text hover:border-studio-emerald transition-colors shrink-0"
            >
              <CheckCheck className="w-3.5 h-3.5 text-studio-emerald" />
              <span>{isKh ? "អនុវត្តទាំងអស់" : "Apply All"}</span>
            </button>
          </div>
        </div>

        {/* Rate & Pitch */}
        <div className="space-y-3 pt-2 border-t border-studio-border">
          <TuningSlider
            label={isKh ? "ល្បឿននិយាយ (Speed / Rate)" : "Voice Speed / Rate"}
            value={voiceConfig.ratePercent}
            min={-40}
            max={60}
            step={2}
            displayValue={`${voiceConfig.ratePercent >= 0 ? "+" : ""}${
              voiceConfig.ratePercent
            }%`}
            onChange={(v) => onChangeVoiceConfig({ ratePercent: v })}
          />
          <TuningSlider
            label={isKh ? "កម្ពស់សំឡេង (Pitch)" : "Voice Pitch"}
            value={voiceConfig.pitchHz}
            min={-20}
            max={20}
            step={1}
            displayValue={`${voiceConfig.pitchHz >= 0 ? "+" : ""}${
              voiceConfig.pitchHz
            }Hz`}
            onChange={(v) => onChangeVoiceConfig({ pitchHz: v })}
          />
        </div>

        {/* Audio Mix Volumes */}
        <div className="space-y-3 pt-2 border-t border-studio-border">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-studio-muted">
            <Volume2 className="w-3.5 h-3.5 text-studio-blue" />
            <span>{isKh ? "ល្បាយសំឡេង (Audio Mix)" : "Audio Mixing"}</span>
          </div>

          <TuningSlider
            label={isKh ? "សំឡេងវីដេអូដើម (Original)" : "Original Video Volume"}
            value={voiceConfig.originalVolume}
            min={0}
            max={1.0}
            step={0.05}
            displayValue={`${Math.round(voiceConfig.originalVolume * 100)}%`}
            onChange={(v) => onChangeVoiceConfig({ originalVolume: v })}
          />
          <TuningSlider
            label={isKh ? "សំឡេងបញ្ចូលខ្មែរ (Dubbed)" : "Dubbed Audio Volume"}
            value={voiceConfig.dubbedVolume}
            min={0}
            max={1.5}
            step={0.05}
            displayValue={`${Math.round(voiceConfig.dubbedVolume * 100)}%`}
            onChange={(v) => onChangeVoiceConfig({ dubbedVolume: v })}
          />

          {/* Auto Vocal Removal (Demucs) */}
          <div className="pt-2 border-t border-studio-border/60 space-y-2.5">
            <label className="flex items-center justify-between gap-2 text-xs cursor-pointer">
              <span className="flex items-center gap-1.5 text-studio-text">
                {isSeparatingAudio ? (
                  <Loader2 className="w-3.5 h-3.5 text-studio-blue animate-spin" />
                ) : (
                  <AudioWaveform className="w-3.5 h-3.5 text-studio-emerald" />
                )}
                <span>
                  {isKh
                    ? "ដកសំឡេងនិយាយចិន ទុកតែភ្លេង (Demucs)"
                    : "Auto Vocal Removal (Demucs)"}
                </span>
              </span>
              <input
                type="checkbox"
                checked={Boolean(voiceConfig.autoVocalRemoval)}
                disabled={isSeparatingAudio}
                onChange={(e) => onToggleVocalRemoval(e.target.checked)}
                className="accent-emerald-500"
              />
            </label>

            {voiceConfig.autoVocalRemoval && (
              <div className="space-y-2 pl-2 border-l-2 border-studio-emerald/40">
                <p className="text-[11px] text-studio-muted">
                  {isSeparatingAudio
                    ? isKh
                      ? "កំពុងបំបែកភ្លេង និងសំឡេងដើម..."
                      : "Separating BGM & SFX with Demucs..."
                    : hasNoVocals
                    ? isKh
                      ? "ភ្លេង/SFX រួចរាល់ (0% សំឡេងនិយាយចិន)"
                      : "Pure BGM/SFX ready (0% original speech)"
                    : hasVideo
                    ? isKh
                      ? "នឹងបំបែកភ្លេងដោយស្វ័យប្រវត្តិពេល Render"
                      : "Will extract BGM automatically on render"
                    : isKh
                    ? "សូមបញ្ចូលវីដេអូ MP4 ជាមុនសិន"
                    : "Upload an MP4 to extract BGM"}
                </p>
                <TuningSlider
                  label={isKh ? "កម្រិតភ្លេង BGM / SFX" : "BGM / SFX Volume"}
                  value={voiceConfig.bgmVolume ?? 0.3}
                  min={0}
                  max={1.2}
                  step={0.05}
                  displayValue={`${Math.round((voiceConfig.bgmVolume ?? 0.3) * 100)}%`}
                  onChange={(v) => onChangeVoiceConfig({ bgmVolume: v })}
                />
              </div>
            )}
          </div>
        </div>

        {/* Toggles */}
        <div className="pt-2 border-t border-studio-border space-y-2">
          <label className="flex items-center justify-between text-xs cursor-pointer">
            <span className="text-studio-text">
              {isKh
                ? "បង្កើនល្បឿនស្វ័យប្រវត្តិកុំឱ្យជាន់គ្នា"
                : "Auto-speed fit (no timestamp overlap)"}
            </span>
            <input
              type="checkbox"
              checked={voiceConfig.autoFit}
              onChange={(e) =>
                onChangeVoiceConfig({ autoFit: e.target.checked })
              }
              className="accent-emerald-500"
            />
          </label>

          <label className="flex items-center justify-between text-xs cursor-pointer">
            <span className="text-studio-text">
              {isKh
                ? "ដុតអក្សររត់ខ្មែរលើវីដេអូពេល Export"
                : "Burn Khmer subtitles into MP4"}
            </span>
            <input
              type="checkbox"
              checked={voiceConfig.burnSubtitles}
              onChange={(e) =>
                onChangeVoiceConfig({ burnSubtitles: e.target.checked })
              }
              className="accent-emerald-500"
            />
          </label>
        </div>
      </div>
    </section>
  );
}
