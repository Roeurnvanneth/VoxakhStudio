import React, { useEffect, useMemo, useRef, useState } from "react";
import TopBar from "./components/TopBar";
import VideoPreviewPanel from "./components/VideoPreviewPanel";
import VideoEditorPanel from "./components/VideoEditorPanel";
import SubtitleTablePanel from "./components/SubtitleTablePanel";
import VoiceTuningPanel from "./components/VoiceTuningPanel";
import BatchQueuePanel from "./components/BatchQueuePanel";
import {
  LicenseGateModal,
  RenderResultModal,
  SettingsModal,
  ViralMetaModal,
} from "./components/SettingsModal";
import { parseSrtFile } from "./utils/srtParser";
import {
  cancelBatchApi,
  extractSubtitlesApi,
  generateBatchTtsApi,
  generateLineTtsApi,
  generateRecapApi,
  generateViralMetaApi,
  getBatchStatusApi,
  getLicenseStatusApi,
  renderFinalMp4Api,
  separateVocalsApi,
  startBatchApi,
  translateSubtitlesApi,
  uploadAssetApi,
  uploadVideoFile,
  verifyLicenseApi,
} from "./utils/api";

const DEFAULT_GEMINI_MODEL = "gemini-3.8-flash";

function normalizeGeminiModel(value) {
  const trimmed = (value || "").trim();
  if (!trimmed || trimmed.toLowerCase().startsWith("gemini-2.5")) {
    return DEFAULT_GEMINI_MODEL;
  }
  return trimmed;
}

const DEFAULT_EDITOR_CONFIG = {
  brightness: 1.0,
  contrast: 1.0,
  saturation: 1.0,
  zoom: 1.0,
  speed: 1.0,
  aspect_ratio: "16:9",
  top_title: "",
  top_title_color: "#FACC15",
  blur_box: {
    enabled: true,
    style: "blur",
    x_percent: 5.0,
    y_percent: 78.0,
    width_percent: 90.0,
    height_percent: 16.0,
    blur_radius: 24,
  },
  watermark: {
    enabled: false,
    asset_id: null,
    position: "top-right",
    scale_percent: 14.0,
    opacity: 0.85,
  },
  intro_asset_id: null,
  outro_asset_id: null,
};

export default function App() {
  const [theme, setTheme] = useState(
    () => localStorage.getItem("voxakh_theme") || "dark"
  );
  const [langMode, setLangMode] = useState("en");

  // Gemini Settings
  const [apiKey, setApiKey] = useState(
    () => localStorage.getItem("voxakh_gemini_key") || ""
  );
  const [geminiModel, setGeminiModel] = useState(() => {
    const saved = localStorage.getItem("voxakh_gemini_model");
    const migrated = normalizeGeminiModel(saved);
    if (saved && saved !== migrated) {
      localStorage.setItem("voxakh_gemini_model", migrated);
    }
    return migrated;
  });
  const [settingsOpen, setSettingsOpen] = useState(false);

  // Video & Player State
  const videoRef = useRef(null);
  const previewAudioRef = useRef(null);
  const [videoMeta, setVideoMeta] = useState(null);
  const [videoSrc, setVideoSrc] = useState("");
  const [currentTimeMs, setCurrentTimeMs] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);

  // Editor & Voice Tuning State
  const [editorConfig, setEditorConfig] = useState(DEFAULT_EDITOR_CONFIG);
  const [voiceConfig, setVoiceConfig] = useState({
    defaultVoice: "km-KH-PisethNeural",
    ratePercent: -5,
    pitchHz: 0,
    originalVolume: 0.0,
    dubbedVolume: 1.0,
    bgmVolume: 0.3,
    autoFit: true,
    burnSubtitles: true,
    autoVocalRemoval: false,
  });

  // Subtitles & TTS State
  const [lines, setLines] = useState([]);
  const [studioMode, setStudioMode] = useState("dubbing"); // "dubbing" | "recap"
  const [whisperLanguage, setWhisperLanguage] = useState("auto");
  const [whisperModel, setWhisperModel] = useState("tiny");
  const [playingLineId, setPlayingLineId] = useState(null);
  const [loadingLineId, setLoadingLineId] = useState(null);

  // License, Branding, Viral Meta & Batch Queue State
  const [activeTab, setActiveTab] = useState("studio"); // "studio" | "batch"
  const [licenseStatus, setLicenseStatus] = useState(null);
  const [licenseModalOpen, setLicenseModalOpen] = useState(false);
  const [isVerifyingLicense, setIsVerifyingLicense] = useState(false);
  const [licenseError, setLicenseError] = useState("");
  const [isSeparatingAudio, setIsSeparatingAudio] = useState(false);
  const [demucsReadyVideoId, setDemucsReadyVideoId] = useState(null);
  const [isGeneratingRecap, setIsGeneratingRecap] = useState(false);
  const [brandingAssets, setBrandingAssets] = useState({
    logo: null,
    intro: null,
    outro: null,
  });
  const [uploadingAssetType, setUploadingAssetType] = useState(null);
  const [viralMeta, setViralMeta] = useState(null);
  const [viralModalOpen, setViralModalOpen] = useState(false);
  const [isGeneratingViral, setIsGeneratingViral] = useState(false);
  const [queuedUploads, setQueuedUploads] = useState([]);
  const [isUploadingBatch, setIsUploadingBatch] = useState(false);
  const [batchJob, setBatchJob] = useState(null);

  // Async Loading & Toast Feedback
  const [isUploading, setIsUploading] = useState(false);
  const [isExtracting, setIsExtracting] = useState(false);
  const [isTranslating, setIsTranslating] = useState(false);
  const [isGeneratingBatch, setIsGeneratingBatch] = useState(false);
  const [isRendering, setIsRendering] = useState(false);
  const [renderResult, setRenderResult] = useState(null);
  const [statusBanner, setStatusBanner] = useState(null);

  // Poll batch status while a batch queue job is running
  useEffect(() => {
    if (!batchJob || batchJob.status !== "running") return;
    const timer = setInterval(async () => {
      try {
        const latest = await getBatchStatusApi(batchJob.batch_id);
        setBatchJob(latest);
        if (latest.status !== "running") {
          showBanner(
            latest.failed > 0 ? "info" : "success",
            `Batch #${latest.batch_id} ${latest.status}: ${latest.completed}/${latest.total} completed.`
          );
        }
      } catch {
        // Keep polling gracefully
      }
    }, 1500);
    return () => clearInterval(timer);
  }, [batchJob?.batch_id, batchJob?.status]);

  // Check license status on startup
  useEffect(() => {
    getLicenseStatusApi()
      .then((status) => {
        setLicenseStatus(status);
        if (!status.licensed) {
          setLicenseModalOpen(true);
        }
      })
      .catch(() => {
        // Keep app usable if backend is still booting
      });
  }, []);

  // Sync Eye-Comfort theme attribute
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("voxakh_theme", theme);
  }, [theme]);

  // Video timeupdate listener
  useEffect(() => {
    const el = videoRef.current;
    if (!el) return;

    const onTimeUpdate = () => setCurrentTimeMs(Math.round(el.currentTime * 1000));
    const onPlay = () => setIsPlaying(true);
    const onPause = () => setIsPlaying(false);

    el.addEventListener("timeupdate", onTimeUpdate);
    el.addEventListener("play", onPlay);
    el.addEventListener("pause", onPause);
    return () => {
      el.removeEventListener("timeupdate", onTimeUpdate);
      el.removeEventListener("play", onPlay);
      el.removeEventListener("pause", onPause);
    };
  }, [videoSrc]);

  const showBanner = (type, message) => {
    setStatusBanner({ type, message });
    if (type === "success") {
      setTimeout(() => {
        setStatusBanner((prev) => (prev?.message === message ? null : prev));
      }, 6000);
    }
  };

  const activeSubtitle = useMemo(
    () =>
      lines.find(
        (l) => currentTimeMs >= l.start_ms && currentTimeMs <= l.end_ms
      ) || null,
    [lines, currentTimeMs]
  );

  const handleTogglePlay = () => {
    const el = videoRef.current;
    if (!el) return;
    if (el.paused) {
      el.play().catch(() => {});
    } else {
      el.pause();
    }
  };

  const handleSeekMs = (ms) => {
    const el = videoRef.current;
    if (!el) return;
    el.currentTime = ms / 1000;
    setCurrentTimeMs(ms);
  };

  const handleUploadVideo = async (file) => {
    setIsUploading(true);
    showBanner("info", `Uploading & inspecting ${file.name}...`);
    try {
      const meta = await uploadVideoFile(file);
      setVideoMeta(meta);
      setVideoSrc(meta.video_url);
      setCurrentTimeMs(0);
      setIsPlaying(false);
      showBanner("success", `Uploaded ${meta.filename} (${meta.duration_sec}s)`);
    } catch (err) {
      showBanner("error", err.message);
    } finally {
      setIsUploading(false);
    }
  };

  const handleExtractWhisper = async () => {
    if (!videoMeta) return;
    setIsExtracting(true);
    showBanner(
      "info",
      `Extracting 16kHz audio & running Whisper (${whisperModel}) on CPU...`
    );
    try {
      const data = await extractSubtitlesApi({
        videoId: videoMeta.video_id,
        language: whisperLanguage,
        modelSize: whisperModel,
      });
      setLines(
        data.lines.map((l) => ({
          ...l,
          voice: voiceConfig.defaultVoice,
        }))
      );
      showBanner(
        "success",
        `Extracted ${data.lines.length} lines (${data.detected_language})`
      );
    } catch (err) {
      showBanner("error", err.message);
    } finally {
      setIsExtracting(false);
    }
  };

  const handleImportSrt = async (file) => {
    try {
      const text = await file.text();
      const parsed = parseSrtFile(text, voiceConfig.defaultVoice);
      if (parsed.length === 0) {
        showBanner("error", "No valid SRT subtitle blocks found in file.");
        return;
      }
      setLines(parsed);
      showBanner("success", `Imported ${parsed.length} subtitle lines from ${file.name}`);
    } catch (err) {
      showBanner("error", err.message);
    }
  };

  const handleTranslateGemini = async () => {
    if (lines.length === 0) return;
    setIsTranslating(true);
    showBanner(
      "info",
      apiKey
        ? `Translating ${lines.length} lines to Khmer using ${geminiModel}...`
        : `Translating ${lines.length} lines to Khmer using Free Fallback...`
    );
    try {
      const data = await translateSubtitlesApi({
        lines,
        apiKey: apiKey || null,
        model: geminiModel,
      });
      setLines(data.lines);
      showBanner(
        "success",
        data.notice
          ? `${data.notice} (${data.lines.length} lines)`
          : `Translated ${data.lines.length} lines to natural Khmer!`
      );
    } catch (err) {
      showBanner("error", err.message);
    } finally {
      setIsTranslating(false);
    }
  };

  const playAudioUrl = (lineId, audioUrl) => {
    if (previewAudioRef.current) {
      previewAudioRef.current.pause();
    }
    const audio = new Audio(`${audioUrl}?t=${Date.now()}`);
    previewAudioRef.current = audio;
    setPlayingLineId(lineId);
    audio.onended = () => setPlayingLineId(null);
    audio.onerror = () => {
      setPlayingLineId(null);
      showBanner("error", `Failed to play audio preview for line #${lineId}.`);
    };
    audio.play().catch((err) => {
      setPlayingLineId(null);
      showBanner("error", `Audio playback blocked: ${err.message}`);
    });
  };

  const handlePreviewLineAudio = async (line) => {
    if (playingLineId === line.id && previewAudioRef.current) {
      previewAudioRef.current.pause();
      setPlayingLineId(null);
      return;
    }
    if (!videoMeta) return;

    // Generate or re-generate line TTS cleanly before playback
    setLoadingLineId(line.id);
    try {
      const sorted = [...lines].sort((a, b) => a.start_ms - b.start_ms);
      const idx = sorted.findIndex((l) => l.id === line.id);
      const nextStartMs = idx >= 0 && idx + 1 < sorted.length ? sorted[idx + 1].start_ms : null;

      const res = await generateLineTtsApi({
        videoId: videoMeta.video_id,
        line,
        nextStartMs,
        ratePercent: voiceConfig.ratePercent,
        pitchHz: voiceConfig.pitchHz,
        autoFit: voiceConfig.autoFit,
      });

      setLines((prev) =>
        prev.map((item) =>
          item.id === line.id
            ? {
                ...item,
                audio_url: res.audio_url,
                audio_duration_ms: res.audio_duration_ms,
                applied_speed: res.applied_speed,
              }
            : item
        )
      );
      playAudioUrl(line.id, res.audio_url);
    } catch (err) {
      showBanner("error", err.message);
    } finally {
      setLoadingLineId(null);
    }
  };

  const handleGenerateAllTts = async () => {
    if (!videoMeta || lines.length === 0) return;
    setIsGeneratingBatch(true);
    showBanner(
      "info",
      `Generating Khmer voices for ${lines.length} lines (Edge-TTS + gTTS fallback)...`
    );
    try {
      const data = await generateBatchTtsApi({
        videoId: videoMeta.video_id,
        lines,
        ratePercent: voiceConfig.ratePercent,
        pitchHz: voiceConfig.pitchHz,
        autoFit: voiceConfig.autoFit,
      });

      const byId = new Map(data.results.map((r) => [r.line_id, r]));
      setLines((prev) =>
        prev.map((item) => {
          const r = byId.get(item.id);
          return r
            ? {
                ...item,
                audio_url: r.audio_url,
                audio_duration_ms: r.audio_duration_ms,
                applied_speed: r.applied_speed,
              }
            : item;
        })
      );
      if (data.results.length === 0) {
        showBanner(
          "error",
          data.notice || "No speakable Khmer text found. Please translate to Khmer first."
        );
      } else {
        showBanner(
          "success",
          data.notice || `Generated Khmer voices for ${data.results.length} lines!`
        );
      }
    } catch (err) {
      showBanner("error", err.message);
    } finally {
      setIsGeneratingBatch(false);
    }
  };

  const handleToggleVocalRemoval = async (enabled) => {
    setVoiceConfig((prev) => ({ ...prev, autoVocalRemoval: enabled }));
    if (!enabled || !videoMeta) return;
    if (demucsReadyVideoId === videoMeta.video_id) return;

    setIsSeparatingAudio(true);
    showBanner("info", "Separating original BGM & SFX with Demucs (htdemucs)...");
    try {
      const res = await separateVocalsApi({ videoId: videoMeta.video_id });
      if (res.has_no_vocals) {
        setDemucsReadyVideoId(videoMeta.video_id);
        showBanner("success", res.notice || "Pure BGM/SFX extracted with Demucs!");
      } else {
        showBanner("info", res.notice || "Demucs fallback active.");
      }
    } catch (err) {
      showBanner("error", err.message);
    } finally {
      setIsSeparatingAudio(false);
    }
  };

  const handleGenerateRecap = async () => {
    if (lines.length === 0) return;
    setIsGeneratingRecap(true);
    showBanner(
      "info",
      apiKey
        ? `Generating Khmer Movie Recap script using ${geminiModel}...`
        : "Generating Khmer Movie Recap script using Free Fallback..."
    );
    try {
      const data = await generateRecapApi({
        lines,
        videoDurationMs: videoMeta?.duration_ms ?? null,
        apiKey: apiKey || null,
        model: geminiModel,
        narratorVoice: voiceConfig.defaultVoice,
      });
      setLines(data.lines);
      showBanner(
        "success",
        data.notice || `Generated ${data.lines.length} Khmer recap segments!`
      );
    } catch (err) {
      showBanner("error", err.message);
    } finally {
      setIsGeneratingRecap(false);
    }
  };

  const handleVerifyLicense = async (licenseKey) => {
    setIsVerifyingLicense(true);
    setLicenseError("");
    try {
      const status = await verifyLicenseApi({
        licenseKey,
        deviceId: licenseStatus?.device_id,
      });
      setLicenseStatus(status);
      setLicenseModalOpen(false);
      showBanner("success", status.notice || "License activated!");
    } catch (err) {
      setLicenseError(err.message);
    } finally {
      setIsVerifyingLicense(false);
    }
  };

  const handleUploadAsset = async (assetType, file) => {
    setUploadingAssetType(assetType);
    showBanner("info", `Uploading ${assetType} (${file.name})...`);
    try {
      const asset = await uploadAssetApi(file, assetType);
      setBrandingAssets((prev) => ({ ...prev, [assetType]: asset }));
      if (assetType === "logo") {
        setEditorConfig((prev) => ({
          ...prev,
          watermark: { ...prev.watermark, enabled: true, asset_id: asset.asset_id },
        }));
      } else if (assetType === "intro") {
        setEditorConfig((prev) => ({ ...prev, intro_asset_id: asset.asset_id }));
      } else if (assetType === "outro") {
        setEditorConfig((prev) => ({ ...prev, outro_asset_id: asset.asset_id }));
      }
      showBanner("success", `Uploaded ${assetType}: ${asset.filename}`);
    } catch (err) {
      showBanner("error", err.message);
    } finally {
      setUploadingAssetType(null);
    }
  };

  const handleClearAsset = (assetType) => {
    setBrandingAssets((prev) => ({ ...prev, [assetType]: null }));
    if (assetType === "logo") {
      setEditorConfig((prev) => ({
        ...prev,
        watermark: { ...prev.watermark, enabled: false, asset_id: null },
      }));
    } else if (assetType === "intro") {
      setEditorConfig((prev) => ({ ...prev, intro_asset_id: null }));
    } else if (assetType === "outro") {
      setEditorConfig((prev) => ({ ...prev, outro_asset_id: null }));
    }
  };

  const handleGenerateViralMeta = async ({ openModal = true } = {}) => {
    if (lines.length === 0) return;
    if (openModal) setViralModalOpen(true);
    setIsGeneratingViral(true);
    try {
      const data = await generateViralMetaApi({
        lines,
        apiKey: apiKey || null,
        model: geminiModel,
        videoTitle: editorConfig.top_title || videoMeta?.filename || "",
      });
      setViralMeta(data);
      if (openModal) {
        showBanner("success", data.notice || "Generated viral hooks, caption & hashtags!");
      }
    } catch (err) {
      showBanner("error", err.message);
    } finally {
      setIsGeneratingViral(false);
    }
  };

  const handleUploadBatchEpisodes = async (files) => {
    setIsUploadingBatch(true);
    showBanner("info", `Uploading ${files.length} MP4 episode(s) to queue...`);
    try {
      const uploaded = [];
      for (const file of files) {
        const meta = await uploadVideoFile(file);
        uploaded.push(meta);
      }
      setBatchJob(null);
      setQueuedUploads((prev) => [...prev, ...uploaded]);
      showBanner("success", `Added ${uploaded.length} episode(s) to Batch Queue!`);
    } catch (err) {
      showBanner("error", err.message);
    } finally {
      setIsUploadingBatch(false);
    }
  };

  const handleStartBatch = async () => {
    if (queuedUploads.length === 0) return;
    const filenames = {};
    for (const ep of queuedUploads) {
      filenames[ep.video_id] = ep.filename;
    }
    try {
      const job = await startBatchApi({
        video_ids: queuedUploads.map((ep) => ep.video_id),
        filenames,
        whisper_language: whisperLanguage === "auto" ? null : whisperLanguage,
        whisper_model: whisperModel,
        api_key: apiKey || null,
        gemini_model: geminiModel,
        studio_mode: studioMode,
        default_voice: voiceConfig.defaultVoice,
        rate_percent: voiceConfig.ratePercent,
        pitch_hz: voiceConfig.pitchHz,
        auto_fit: voiceConfig.autoFit,
        burn_subtitles: voiceConfig.burnSubtitles,
        auto_vocal_removal: voiceConfig.autoVocalRemoval,
        original_volume: voiceConfig.originalVolume,
        dubbed_volume: voiceConfig.dubbedVolume,
        bgm_volume: voiceConfig.bgmVolume,
        editor: editorConfig,
      });
      setBatchJob(job);
      showBanner("info", `Started Batch #${job.batch_id} (${job.total} episodes).`);
    } catch (err) {
      showBanner("error", err.message);
    }
  };

  const handleCancelBatch = async () => {
    if (!batchJob) return;
    try {
      const updated = await cancelBatchApi(batchJob.batch_id);
      setBatchJob(updated);
      showBanner("info", `Batch #${updated.batch_id} cancelled.`);
    } catch (err) {
      showBanner("error", err.message);
    }
  };

  const handleRenderMp4 = async () => {
    if (!videoMeta) return;
    setIsRendering(true);
    showBanner(
      "info",
      editorConfig.aspect_ratio === "9:16"
        ? "Rendering 9:16 TikTok/Reels MP4 with blurred backdrop & ASS Karaoke..."
        : "Mixing audio & encoding final MP4 with FFmpeg (ultrafast preset)..."
    );
    try {
      const result = await renderFinalMp4Api({
        video_id: videoMeta.video_id,
        lines,
        editor: editorConfig,
        original_volume: voiceConfig.originalVolume,
        dubbed_volume: voiceConfig.dubbedVolume,
        bgm_volume: voiceConfig.bgmVolume,
        burn_subtitles: voiceConfig.burnSubtitles,
        auto_vocal_removal: voiceConfig.autoVocalRemoval,
      });
      setRenderResult(result);
      showBanner("success", "Final MP4 rendered successfully!");
      if (lines.length > 0) {
        handleGenerateViralMeta({ openModal: false });
      }
    } catch (err) {
      showBanner("error", err.message);
    } finally {
      setIsRendering(false);
    }
  };

  const handleUpdateLine = (lineId, patch) => {
    setLines((prev) =>
      prev.map((item) => (item.id === lineId ? { ...item, ...patch } : item))
    );
  };

  const handleSaveSettings = ({ apiKey: nextKey, geminiModel: nextModel }) => {
    setApiKey(nextKey);
    setGeminiModel(nextModel);
    localStorage.setItem("voxakh_gemini_key", nextKey);
    localStorage.setItem("voxakh_gemini_model", nextModel);
    showBanner("success", "Gemini API settings saved.");
  };

  return (
    <div className="h-screen w-screen flex flex-col bg-studio-bg text-studio-text overflow-hidden">
      <TopBar
        activeTab={activeTab}
        onChangeTab={setActiveTab}
        batchRunningCount={
          batchJob?.status === "running"
            ? Math.max(0, batchJob.total - batchJob.completed - batchJob.failed)
            : 0
        }
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
        langMode={langMode}
        onToggleLangMode={() => setLangMode((m) => (m === "en" ? "km" : "en"))}
        hasApiKey={Boolean(apiKey)}
        onOpenSettings={() => setSettingsOpen(true)}
        licenseStatus={licenseStatus}
        onOpenLicense={() => {
          setLicenseError("");
          setLicenseModalOpen(true);
        }}
        onRender={handleRenderMp4}
        isRendering={isRendering}
        canRender={Boolean(videoMeta)}
      />

      {statusBanner && (
        <div
          className={`mx-3 mt-2 px-3.5 py-2 rounded-xl text-xs font-medium flex items-center justify-between border shrink-0 ${
            statusBanner.type === "error"
              ? "bg-red-500/10 border-red-500/40 text-red-400"
              : statusBanner.type === "info"
              ? "bg-studio-blue/15 border-studio-blue/40 text-studio-blue"
              : "bg-studio-emerald/15 border-studio-emerald/40 text-studio-emerald"
          }`}
        >
          <span className="break-words">{statusBanner.message}</span>
          <button
            type="button"
            onClick={() => setStatusBanner(null)}
            className="ml-4 opacity-75 hover:opacity-100 shrink-0"
          >
            ✕
          </button>
        </div>
      )}

      {activeTab === "batch" ? (
        <BatchQueuePanel
          queuedUploads={queuedUploads}
          onUploadEpisodes={handleUploadBatchEpisodes}
          onRemoveQueuedEpisode={(vid) =>
            setQueuedUploads((prev) => prev.filter((ep) => ep.video_id !== vid))
          }
          onClearQueued={() => {
            setQueuedUploads([]);
            setBatchJob(null);
          }}
          isUploadingBatch={isUploadingBatch}
          batchJob={batchJob}
          onStartBatch={handleStartBatch}
          onCancelBatch={handleCancelBatch}
          editorConfig={editorConfig}
          voiceConfig={voiceConfig}
          whisperModel={whisperModel}
          studioMode={studioMode}
          langMode={langMode}
        />
      ) : (
        /* 4-Quadrant Studio Workspace */
        <main className="flex-1 min-h-0 p-3 grid grid-cols-1 lg:grid-cols-12 grid-rows-2 gap-3">
          {/* Top-Left: Video Player Preview */}
          <div className="lg:col-span-7 min-h-0">
            <VideoPreviewPanel
              videoMeta={videoMeta}
              videoSrc={videoSrc}
              videoRef={videoRef}
              currentTimeMs={currentTimeMs}
              isPlaying={isPlaying}
              onTogglePlay={handleTogglePlay}
              onSeekMs={handleSeekMs}
              onUploadVideo={handleUploadVideo}
              isUploading={isUploading}
              editorConfig={editorConfig}
              brandingAssets={brandingAssets}
              onChangeBlurBox={(patch) =>
                setEditorConfig((prev) => ({
                  ...prev,
                  blur_box: { ...prev.blur_box, ...patch },
                }))
              }
              activeSubtitle={activeSubtitle}
              langMode={langMode}
            />
          </div>

          {/* Top-Right: Video, 9:16 & Branding Editor */}
          <div className="lg:col-span-5 min-h-0">
            <VideoEditorPanel
              editorConfig={editorConfig}
              onChangeEditor={(patch) =>
                setEditorConfig((prev) => ({ ...prev, ...patch }))
              }
              onChangeBlurBox={(patch) =>
                setEditorConfig((prev) => ({
                  ...prev,
                  blur_box: { ...prev.blur_box, ...patch },
                }))
              }
              onChangeWatermark={(patch) =>
                setEditorConfig((prev) => ({
                  ...prev,
                  watermark: { ...prev.watermark, ...patch },
                }))
              }
              onUploadAsset={handleUploadAsset}
              onClearAsset={handleClearAsset}
              brandingAssets={brandingAssets}
              uploadingAssetType={uploadingAssetType}
              onResetEditor={() => {
                setEditorConfig(DEFAULT_EDITOR_CONFIG);
                setBrandingAssets({ logo: null, intro: null, outro: null });
              }}
              langMode={langMode}
            />
          </div>

          {/* Bottom-Left: SRT & Translation Table */}
          <div className="lg:col-span-8 min-h-0">
            <SubtitleTablePanel
              lines={lines}
              onUpdateLine={handleUpdateLine}
              onExtractWhisper={handleExtractWhisper}
              onImportSrt={handleImportSrt}
              onTranslateGemini={handleTranslateGemini}
              onGenerateRecap={handleGenerateRecap}
              onGenerateViralMeta={() => handleGenerateViralMeta({ openModal: true })}
              onGenerateAllTts={handleGenerateAllTts}
              onPreviewLineAudio={handlePreviewLineAudio}
              playingLineId={playingLineId}
              loadingLineId={loadingLineId}
              isExtracting={isExtracting}
              isTranslating={isTranslating}
              isGeneratingRecap={isGeneratingRecap}
              isGeneratingViral={isGeneratingViral}
              isGeneratingBatch={isGeneratingBatch}
              hasVideo={Boolean(videoMeta)}
              studioMode={studioMode}
              onChangeStudioMode={setStudioMode}
              whisperLanguage={whisperLanguage}
              onChangeWhisperLanguage={setWhisperLanguage}
              whisperModel={whisperModel}
              onChangeWhisperModel={setWhisperModel}
              activeLineId={activeSubtitle?.id ?? null}
              onJumpToMs={handleSeekMs}
              langMode={langMode}
            />
          </div>

          {/* Bottom-Right: Voice Tuning */}
          <div className="lg:col-span-4 min-h-0">
            <VoiceTuningPanel
              voiceConfig={voiceConfig}
              onChangeVoiceConfig={(patch) =>
                setVoiceConfig((prev) => ({ ...prev, ...patch }))
              }
              onApplyDefaultVoiceToAll={() => {
                setLines((prev) =>
                  prev.map((item) => ({ ...item, voice: voiceConfig.defaultVoice }))
                );
                showBanner("success", `Applied ${voiceConfig.defaultVoice} to all lines.`);
              }}
              onToggleVocalRemoval={handleToggleVocalRemoval}
              isSeparatingAudio={isSeparatingAudio}
              hasNoVocals={Boolean(videoMeta && demucsReadyVideoId === videoMeta.video_id)}
              hasVideo={Boolean(videoMeta)}
              langMode={langMode}
            />
          </div>
        </main>
      )}

      <SettingsModal
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        apiKey={apiKey}
        geminiModel={geminiModel}
        onSave={handleSaveSettings}
        langMode={langMode}
      />

      <LicenseGateModal
        isOpen={licenseModalOpen}
        onClose={() => setLicenseModalOpen(false)}
        licenseStatus={licenseStatus}
        onVerifyLicense={handleVerifyLicense}
        isVerifying={isVerifyingLicense}
        errorMessage={licenseError}
        langMode={langMode}
      />

      <ViralMetaModal
        isOpen={viralModalOpen}
        onClose={() => setViralModalOpen(false)}
        viralMeta={viralMeta}
        isGenerating={isGeneratingViral}
        onRegenerate={() => handleGenerateViralMeta({ openModal: true })}
        langMode={langMode}
      />

      <RenderResultModal
        result={renderResult}
        onClose={() => setRenderResult(null)}
        viralMeta={viralMeta}
        isGeneratingViral={isGeneratingViral}
        onGenerateViralMeta={() => handleGenerateViralMeta({ openModal: false })}
        langMode={langMode}
      />
    </div>
  );
}
