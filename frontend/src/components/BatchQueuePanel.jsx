import React, { useRef } from "react";
import {
  Layers,
  Upload,
  Play,
  Square,
  Download,
  Loader2,
  Trash2,
  CheckCircle2,
  AlertCircle,
} from "lucide-react";

const STATUS_BADGE = {
  Queued: "bg-slate-500/20 text-slate-300 border-slate-500/30",
  Extracting: "bg-studio-blue/20 text-studio-blue border-studio-blue/40",
  Translating: "bg-indigo-500/20 text-indigo-300 border-indigo-500/40",
  TTS: "bg-purple-500/20 text-purple-300 border-purple-500/40",
  Separating: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  Rendering: "bg-studio-emerald/20 text-studio-emerald border-studio-emerald/40",
  Done: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  Error: "bg-red-500/15 text-red-400 border-red-500/40",
  Cancelled: "bg-slate-600/20 text-slate-400 border-slate-600/40",
};

export default function BatchQueuePanel({
  queuedUploads,
  onUploadEpisodes,
  onRemoveQueuedEpisode,
  onClearQueued,
  isUploadingBatch,
  batchJob,
  onStartBatch,
  onCancelBatch,
  editorConfig,
  voiceConfig,
  whisperModel,
  studioMode,
  langMode,
}) {
  const isKh = langMode === "km";
  const fileInputRef = useRef(null);
  const isRunning = batchJob?.status === "running";

  const displayItems = batchJob
    ? batchJob.items
    : queuedUploads.map((ep) => ({
        video_id: ep.video_id,
        filename: ep.filename,
        status: "Queued",
        detail: `${ep.duration_sec}s · ${ep.width}×${ep.height}`,
      }));

  return (
    <section className="flex-1 min-h-0 flex flex-col bg-studio-panel border border-studio-border rounded-xl overflow-hidden m-3">
      {/* Header & Controls */}
      <div className="px-4 py-3 border-b border-studio-border flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-2.5">
          <Layers className="w-5 h-5 text-studio-blue" />
          <div>
            <h2 className="text-sm font-semibold text-studio-text">
              {isKh
                ? "ជួរដំណើរការស្វ័យប្រវត្តិច្រើនភាគ (Batch Auto-Pilot)"
                : "Batch Processing Queue (Multi-Episode Auto-Pilot)"}
            </h2>
            <p className="text-[11px] text-studio-muted">
              {isKh
                ? "ប្រើការកំណត់បច្ចុប្បន្ន៖ "
                : "Using current settings: "}
              Whisper <span className="text-studio-text font-medium">{whisperModel}</span> ·{" "}
              {studioMode === "recap" ? "Movie Recap" : "Full Dubbing"} ·{" "}
              {editorConfig.aspect_ratio === "9:16" ? "9:16 Reels" : "16:9"} ·{" "}
              {voiceConfig.autoVocalRemoval ? "Demucs BGM" : `Orig ${Math.round(voiceConfig.originalVolume * 100)}%`}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept="video/mp4,video/*"
            className="hidden"
            onChange={(e) => {
              const files = Array.from(e.target.files || []);
              if (files.length > 0) onUploadEpisodes(files);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={isUploadingBatch || isRunning}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text hover:border-studio-blue disabled:opacity-45"
          >
            {isUploadingBatch ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Upload className="w-3.5 h-3.5 text-studio-blue" />
            )}
            <span>
              {isUploadingBatch
                ? isKh
                  ? "កំពុងផ្ទុក MP4..."
                  : "Uploading Episodes..."
                : isKh
                ? "បន្ថែមភាគច្រើន (MP4)"
                : "Add Multiple MP4s"}
            </span>
          </button>

          {!isRunning && queuedUploads.length > 0 && (
            <button
              type="button"
              onClick={onClearQueued}
              className="px-3 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-muted hover:text-red-400"
            >
              {isKh ? "សម្អាតបញ្ជី" : "Clear List"}
            </button>
          )}

          {isRunning ? (
            <button
              type="button"
              onClick={onCancelBatch}
              className="flex items-center gap-1.5 px-4 py-1.5 rounded-xl text-xs font-semibold bg-red-500/20 text-red-300 border border-red-500/40 hover:bg-red-500/30"
            >
              <Square className="w-3.5 h-3.5 fill-current" />
              <span>{isKh ? "បញ្ឈប់ជួរ" : "Cancel Queue"}</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={onStartBatch}
              disabled={queuedUploads.length === 0 || isUploadingBatch}
              className="flex items-center gap-1.5 px-4 py-1.5 rounded-xl text-xs font-semibold bg-studio-emerald hover:bg-studio-emerald-hover disabled:opacity-45 text-white"
            >
              <Play className="w-3.5 h-3.5" />
              <span>
                {isKh
                  ? `ចាប់ផ្ដើម Auto-Pilot (${queuedUploads.length} ភាគ)`
                  : `Start Batch (${queuedUploads.length} episodes)`}
              </span>
            </button>
          )}
        </div>
      </div>

      {/* Batch Summary Bar */}
      {batchJob && (
        <div className="px-4 py-2 bg-studio-elevated border-b border-studio-border flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-3">
            <span className="font-mono text-studio-muted">
              Batch #{batchJob.batch_id}
            </span>
            <span className="text-studio-emerald font-semibold">
              {batchJob.completed} / {batchJob.total}{" "}
              {isKh ? "រួចរាល់" : "completed"}
            </span>
            {batchJob.failed > 0 && (
              <span className="text-red-400">
                {batchJob.failed} {isKh ? "បរាជ័យ" : "failed"}
              </span>
            )}
          </div>
          <span className="text-[11px] font-mono text-studio-muted truncate max-w-md">
            {batchJob.export_dir}
          </span>
        </div>
      )}

      {/* Episode Queue Table */}
      <div className="flex-1 overflow-auto p-4">
        {displayItems.length === 0 ? (
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={isUploadingBatch}
            className="w-full h-full min-h-[260px] border-2 border-dashed border-studio-border rounded-xl flex flex-col items-center justify-center gap-2 text-studio-muted hover:border-studio-blue hover:text-studio-text transition-colors"
          >
            <Layers className="w-10 h-10 text-studio-blue/80" />
            <span className="text-sm font-medium">
              {isKh
                ? "ចុចដើម្បីជ្រើសរើសវីដេអូ ៥–១០ ភាគព្រមគ្នា"
                : "Click to select 5–10 drama MP4 episodes at once"}
            </span>
            <span className="text-xs text-studio-muted">
              Whisper → Translate/Gender → Khmer Voice → Export MP4
            </span>
          </button>
        ) : (
          <table className="w-full text-left border-collapse text-xs">
            <thead className="bg-studio-elevated border-b border-studio-border text-studio-muted">
              <tr>
                <th className="py-2.5 px-3 w-12 font-semibold">#</th>
                <th className="py-2.5 px-3 font-semibold">
                  {isKh ? "ឈ្មោះភាគ (Episode)" : "Episode File"}
                </th>
                <th className="py-2.5 px-3 w-36 font-semibold">
                  {isKh ? "ស្ថានភាព" : "Status"}
                </th>
                <th className="py-2.5 px-3 font-semibold">
                  {isKh ? "ដំណើរការ" : "Details"}
                </th>
                <th className="py-2.5 px-3 w-40 text-right font-semibold">
                  {isKh ? "សកម្មភាព" : "Action"}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-studio-border">
              {displayItems.map((item, idx) => {
                const badgeCls =
                  STATUS_BADGE[item.status] || STATUS_BADGE.Queued;
                const activeSpin = [
                  "Extracting",
                  "Translating",
                  "TTS",
                  "Separating",
                  "Rendering",
                ].includes(item.status);

                return (
                  <tr
                    key={`${item.video_id}-${idx}`}
                    className="hover:bg-[var(--table-row-hover)]"
                  >
                    <td className="py-2.5 px-3 font-mono text-studio-muted">
                      {idx + 1}
                    </td>
                    <td className="py-2.5 px-3 font-medium text-studio-text">
                      {item.filename}
                    </td>
                    <td className="py-2.5 px-3">
                      <span
                        className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${badgeCls}`}
                      >
                        {activeSpin && (
                          <Loader2 className="w-3 h-3 animate-spin" />
                        )}
                        {item.status === "Done" && (
                          <CheckCircle2 className="w-3 h-3" />
                        )}
                        {item.status === "Error" && (
                          <AlertCircle className="w-3 h-3" />
                        )}
                        <span>{item.status}</span>
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-studio-muted">
                      {item.error ? (
                        <span className="text-red-400">{item.error}</span>
                      ) : (
                        <span>{item.detail}</span>
                      )}
                    </td>
                    <td className="py-2.5 px-3 text-right">
                      {item.download_url ? (
                        <a
                          href={item.download_url}
                          download={item.output_filename || `${item.video_id}.mp4`}
                          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-xl text-xs font-semibold bg-studio-emerald hover:bg-studio-emerald-hover text-white"
                        >
                          <Download className="w-3.5 h-3.5" />
                          <span>{isKh ? "ទាញយក MP4" : "Download MP4"}</span>
                        </a>
                      ) : !batchJob ? (
                        <button
                          type="button"
                          onClick={() => onRemoveQueuedEpisode(item.video_id)}
                          className="p-1.5 text-studio-muted hover:text-red-400"
                          title="Remove from queue"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      ) : null}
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
