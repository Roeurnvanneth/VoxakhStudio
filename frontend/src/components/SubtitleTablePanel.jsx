import React, { useRef } from "react";
import {
  Wand2,
  FileUp,
  Sparkles,
  Volume2,
  Play,
  Loader2,
  Captions,
  Square,
  Clapperboard,
  Flame,
} from "lucide-react";

export default function SubtitleTablePanel({
  lines,
  onUpdateLine,
  onExtractWhisper,
  onImportSrt,
  onTranslateGemini,
  onGenerateRecap,
  onGenerateViralMeta,
  onGenerateAllTts,
  onPreviewLineAudio,
  playingLineId,
  loadingLineId,
  isExtracting,
  isTranslating,
  isGeneratingRecap,
  isGeneratingViral,
  isGeneratingBatch,
  hasVideo,
  studioMode,
  onChangeStudioMode,
  whisperLanguage,
  onChangeWhisperLanguage,
  whisperModel,
  onChangeWhisperModel,
  activeLineId,
  onJumpToMs,
  langMode,
}) {
  const isKh = langMode === "km";
  const srtInputRef = useRef(null);
  const hasKhmerText = lines.some((l) => (l.khmer_text || "").trim().length > 0);

  return (
    <section className="flex flex-col bg-studio-panel border border-studio-border rounded-xl overflow-hidden h-full">
      {/* Toolbar */}
      <div className="px-3.5 py-2.5 border-b border-studio-border flex flex-wrap items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-2">
          <Captions className="w-4 h-4 text-studio-emerald" />
          <span className="text-sm font-semibold text-studio-text">
            {isKh ? "តារាងអក្សររត់ និងការបកប្រែ" : "SRT & Translation Table"}
          </span>
          <span className="text-xs px-2 py-0.5 rounded-full bg-studio-elevated border border-studio-border text-studio-muted">
            {lines.length} {isKh ? "បន្ទាត់" : "lines"}
          </span>

          {/* Phase 2 Mode Switcher: Full Dubbing vs Movie Recap Mode */}
          <div className="ml-1 inline-flex rounded-xl bg-studio-elevated border border-studio-border p-0.5 text-[11px]">
            <button
              type="button"
              onClick={() => onChangeStudioMode("dubbing")}
              className={`px-2.5 py-1 rounded-lg font-medium transition-colors ${
                studioMode === "dubbing"
                  ? "bg-studio-emerald text-white"
                  : "text-studio-muted hover:text-studio-text"
              }`}
            >
              {isKh ? "បញ្ចូលសំឡេងពេញ" : "Full Dubbing"}
            </button>
            <button
              type="button"
              onClick={() => onChangeStudioMode("recap")}
              className={`px-2.5 py-1 rounded-lg font-medium transition-colors ${
                studioMode === "recap"
                  ? "bg-studio-blue text-white"
                  : "text-studio-muted hover:text-studio-text"
              }`}
            >
              {isKh ? "សង្ខេបរឿង (Recap)" : "Movie Recap Mode"}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Source Language Selector for Whisper */}
          <select
            value={whisperLanguage}
            onChange={(e) => onChangeWhisperLanguage(e.target.value)}
            disabled={isExtracting}
            title="Source audio language for Whisper"
            className="px-2.5 py-1.5 rounded-xl text-xs bg-studio-elevated border border-studio-border text-studio-text focus:outline-none focus:border-studio-blue disabled:opacity-50"
          >
            <option value="auto">Auto Lang</option>
            <option value="zh">Chinese (中文)</option>
            <option value="en">English</option>
          </select>

          {/* Whisper Model Selector */}
          <select
            value={whisperModel}
            onChange={(e) => onChangeWhisperModel(e.target.value)}
            disabled={isExtracting}
            title="Whisper CPU model size"
            className="px-2.5 py-1.5 rounded-xl text-xs bg-studio-elevated border border-studio-border text-studio-text focus:outline-none focus:border-studio-blue disabled:opacity-50"
          >
            <option value="tiny">Whisper: Tiny (Ultra-Fast)</option>
            <option value="base">Whisper: Base (Balanced)</option>
          </select>

          {/* Auto-Extract SRT (Whisper) */}
          <button
            type="button"
            onClick={onExtractWhisper}
            disabled={!hasVideo || isExtracting || isTranslating || isGeneratingRecap || isGeneratingBatch}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-studio-blue hover:bg-studio-blue-hover disabled:opacity-45 text-white transition-colors"
          >
            {isExtracting ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Wand2 className="w-3.5 h-3.5" />
            )}
            <span>
              {isExtracting
                ? isKh
                  ? "កំពុងដកស្រង់សំឡេង..."
                  : "Extracting Speech..."
                : isKh
                ? "ដកស្រង់ SRT (Whisper)"
                : "Auto-Extract SRT (Whisper)"}
            </span>
          </button>

          {/* Import SRT */}
          <input
            ref={srtInputRef}
            type="file"
            accept=".srt"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) onImportSrt(file);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            onClick={() => srtInputRef.current?.click()}
            disabled={isExtracting || isTranslating || isGeneratingRecap || isGeneratingBatch}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text hover:border-studio-muted disabled:opacity-45 transition-colors"
          >
            <FileUp className="w-3.5 h-3.5" />
            <span>{isKh ? "នាំចូល SRT" : "Import SRT"}</span>
          </button>

          {studioMode === "recap" ? (
            /* Movie Recap Mode: Generate Khmer Recap Script (AI) */
            <button
              type="button"
              onClick={onGenerateRecap}
              disabled={lines.length === 0 || isGeneratingRecap || isExtracting || isTranslating || isGeneratingBatch}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-studio-blue/15 text-studio-blue border border-studio-blue/40 hover:bg-studio-blue/25 disabled:opacity-45 transition-colors"
            >
              {isGeneratingRecap ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Clapperboard className="w-3.5 h-3.5" />
              )}
              <span>
                {isGeneratingRecap
                  ? isKh
                    ? "កំពុងសរសេរស្គ្រីបសង្ខេប..."
                    : "Generating Recap..."
                  : isKh
                  ? "បង្កើតស្គ្រីបសង្ខេបរឿង (AI)"
                  : "Generate Khmer Recap Script (AI)"}
              </span>
            </button>
          ) : (
            /* Full Dubbing Mode: AI Translate All to Khmer (Gemini) */
            <button
              type="button"
              onClick={onTranslateGemini}
              disabled={lines.length === 0 || isTranslating || isExtracting || isGeneratingRecap || isGeneratingBatch}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-studio-blue/15 text-studio-blue border border-studio-blue/40 hover:bg-studio-blue/25 disabled:opacity-45 transition-colors"
            >
              {isTranslating ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Sparkles className="w-3.5 h-3.5" />
              )}
              <span>
                {isTranslating
                  ? isKh
                    ? `កំពុងបកប្រែ ${lines.length} បន្ទាត់...`
                    : `Translating ${lines.length} lines...`
                  : isKh
                  ? "បកប្រែទៅខ្មែរ (Gemini)"
                  : "AI Translate All to Khmer (Gemini)"}
              </span>
            </button>
          )}

          {/* Generate All Voices (Edge-TTS) */}
          <button
            type="button"
            onClick={onGenerateAllTts}
            disabled={
              !hasVideo ||
              lines.length === 0 ||
              !hasKhmerText ||
              isGeneratingBatch ||
              isExtracting ||
              isTranslating ||
              isGeneratingRecap
            }
            title={
              !hasKhmerText && lines.length > 0
                ? isKh
                  ? "សូមបកប្រែទៅខ្មែរជាមុនសិន"
                  : "Translate to Khmer first"
                : ""
            }
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-studio-emerald hover:bg-studio-emerald-hover disabled:opacity-45 disabled:cursor-not-allowed text-white transition-colors"
          >
            {isGeneratingBatch ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Volume2 className="w-3.5 h-3.5" />
            )}
            <span>
              {isGeneratingBatch
                ? isKh
                  ? "កំពុងបង្កើតសំឡេង..."
                  : "Generating Voices..."
                : isKh
                ? "បង្កើតសំឡេងទាំងអស់ (Edge-TTS)"
                : "Generate All Voices (Edge-TTS)"}
            </span>
          </button>
          {lines.length > 0 && !hasKhmerText && !isTranslating && (
            <span className="text-[11px] text-amber-400">
              {isKh ? "សូមបកប្រែទៅខ្មែរជាមុនសិន" : "Translate to Khmer first"}
            </span>
          )}

          {/* Phase 3A: Generate Viral Caption & Hashtags */}
          <button
            type="button"
            onClick={onGenerateViralMeta}
            disabled={lines.length === 0 || isGeneratingViral}
            title="Generate viral Khmer hooks, caption, and hashtags"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-amber-500/15 text-amber-300 border border-amber-500/40 hover:bg-amber-500/25 disabled:opacity-45 transition-colors"
          >
            {isGeneratingViral ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Flame className="w-3.5 h-3.5" />
            )}
            <span>
              {isGeneratingViral
                ? isKh
                  ? "កំពុងបង្កើត Caption..."
                  : "Generating Viral..."
                : isKh
                ? "បង្កើត Caption & Hashtags"
                : "Generate Viral Caption & Hashtags"}
            </span>
          </button>
        </div>
      </div>

      {/* Table */}
      <div className="flex-1 overflow-auto">
        {lines.length === 0 ? (
          <div className="h-full min-h-[180px] flex flex-col items-center justify-center text-center p-6 text-studio-muted">
            <Captions className="w-8 h-8 mb-2 opacity-60" />
            <p className="text-sm font-medium text-studio-text">
              {isKh
                ? "មិនទាន់មានអក្សររត់នៅឡើយទេ"
                : "No subtitles loaded yet"}
            </p>
            <p className="text-xs mt-1 max-w-md">
              {isKh
                ? "សូមបញ្ចូលវីដេអូ MP4 រួចចុច Auto-Extract SRT (Whisper) ឬនាំចូលឯកសារ .SRT ។"
                : "Upload an MP4 video and click Auto-Extract SRT (Whisper), or import an existing .srt file."}
            </p>
          </div>
        ) : (
          <table className="w-full text-left border-collapse text-xs">
            <thead className="sticky top-0 z-10 bg-studio-elevated border-b border-studio-border text-studio-muted">
              <tr>
                <th className="py-2 px-2.5 w-10 font-semibold">#</th>
                <th className="py-2 px-2.5 w-40 font-semibold">
                  {isKh ? "ពេលវេលា" : "Timestamp"}
                </th>
                <th className="py-2 px-2.5 w-1/4 font-semibold">
                  {isKh ? "អត្ថបទដើម" : "Original Text"}
                </th>
                <th className="py-2 px-2.5 font-semibold">
                  {isKh ? "ការបកប្រែជាភាសាខ្មែរ" : "Khmer Translation"}
                </th>
                <th className="py-2 px-2.5 w-44 font-semibold">
                  {isKh ? "សំឡេងតួអង្គ" : "Voice Selector"}
                </th>
                <th className="py-2 px-2.5 w-24 text-center font-semibold">
                  {isKh ? "ស្ដាប់សាក" : "Preview"}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-studio-border">
              {lines.map((line) => {
                const isActive = line.id === activeLineId;
                const isLineLoading = loadingLineId === line.id;
                const isLinePlaying = playingLineId === line.id;

                return (
                  <tr
                    key={line.id}
                    className={`transition-colors ${
                      isActive
                        ? "bg-studio-emerald/10"
                        : "hover:bg-[var(--table-row-hover)]"
                    }`}
                  >
                    <td className="py-2 px-2.5 align-top font-mono text-studio-muted">
                      {line.id}
                    </td>

                    <td className="py-2 px-2.5 align-top">
                      <button
                        type="button"
                        onClick={() => onJumpToMs(line.start_ms)}
                        title="Click to seek video to this line"
                        className="text-left font-mono text-[11px] text-studio-blue hover:underline leading-relaxed"
                      >
                        <div>{line.start_srt}</div>
                        <div className="text-studio-muted">{line.end_srt}</div>
                      </button>
                    </td>

                    <td className="py-2 px-2.5 align-top">
                      <textarea
                        rows={2}
                        value={line.original_text}
                        onChange={(e) =>
                          onUpdateLine(line.id, { original_text: e.target.value })
                        }
                        className="w-full px-2 py-1.5 rounded-lg bg-[var(--input-bg)] border border-studio-border text-studio-text focus:outline-none focus:border-studio-blue resize-y leading-relaxed"
                      />
                    </td>

                    <td className="py-2 px-2.5 align-top">
                      <textarea
                        rows={2}
                        value={line.khmer_text}
                        placeholder={
                          isKh ? "បញ្ចូលការបកប្រែខ្មែរ..." : "Khmer translation..."
                        }
                        onChange={(e) =>
                          onUpdateLine(line.id, { khmer_text: e.target.value })
                        }
                        className="w-full px-2 py-1.5 rounded-lg bg-[var(--input-bg)] border border-studio-border text-studio-text font-khmer text-[13px] focus:outline-none focus:border-studio-emerald resize-y leading-relaxed"
                      />
                    </td>

                    <td className="py-2 px-2.5 align-top">
                      <select
                        value={line.voice}
                        onChange={(e) =>
                          onUpdateLine(line.id, { voice: e.target.value })
                        }
                        className="w-full px-2 py-1.5 rounded-lg bg-[var(--input-bg)] border border-studio-border text-studio-text focus:outline-none focus:border-studio-emerald"
                      >
                        <option value="km-KH-PisethNeural">
                          Piseth (Male)
                        </option>
                        <option value="km-KH-SreymomNeural">
                          Sreymom (Female)
                        </option>
                      </select>
                      {line.applied_speed && line.applied_speed > 1.01 && (
                        <span className="inline-block mt-1 text-[10px] px-1.5 py-0.5 rounded bg-studio-blue/15 text-studio-blue">
                          Auto-fit {line.applied_speed.toFixed(2)}x
                        </span>
                      )}
                    </td>

                    <td className="py-2 px-2.5 align-top text-center">
                      <button
                        type="button"
                        onClick={() => onPreviewLineAudio(line)}
                        disabled={
                          !hasVideo ||
                          isLineLoading ||
                          !(line.khmer_text || "").trim()
                        }
                        title={
                          !(line.khmer_text || "").trim()
                            ? isKh
                              ? "សូមបកប្រែទៅខ្មែរជាមុនសិន"
                              : "Translate to Khmer first"
                            : line.audio_url
                            ? "Play generated Khmer voice"
                            : "Generate & preview Khmer voice"
                        }
                        className={`inline-flex items-center justify-center w-8 h-8 rounded-xl border transition-colors ${
                          isLinePlaying
                            ? "bg-studio-emerald text-white border-studio-emerald"
                            : line.audio_url
                            ? "bg-studio-emerald/15 text-studio-emerald border-studio-emerald/40 hover:bg-studio-emerald/25"
                            : "bg-studio-elevated text-studio-text border-studio-border hover:border-studio-blue"
                        } disabled:opacity-45`}
                      >
                        {isLineLoading ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : isLinePlaying ? (
                          <Square className="w-3 h-3 fill-current" />
                        ) : (
                          <Play className="w-3.5 h-3.5 ml-0.5" />
                        )}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}
