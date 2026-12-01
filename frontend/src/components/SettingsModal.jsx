import React, { useEffect, useState } from "react";
import {
  X,
  KeyRound,
  CheckCircle2,
  Download,
  ShieldCheck,
  Loader2,
  Copy,
  Check,
  Flame,
} from "lucide-react";

const DEFAULT_GEMINI_MODEL = "gemini-3.8-flash";

function normalizeDraftModel(model) {
  const trimmed = (model || "").trim();
  if (!trimmed || trimmed.toLowerCase().startsWith("gemini-2.5")) {
    return DEFAULT_GEMINI_MODEL;
  }
  return trimmed;
}

export function SettingsModal({
  isOpen,
  onClose,
  apiKey,
  geminiModel,
  onSave,
  langMode,
}) {
  const [draftKey, setDraftKey] = useState(apiKey);
  const [draftModel, setDraftModel] = useState(() => normalizeDraftModel(geminiModel));
  const isKh = langMode === "km";

  useEffect(() => {
    if (isOpen) {
      setDraftKey(apiKey);
      setDraftModel(normalizeDraftModel(geminiModel));
    }
  }, [isOpen, apiKey, geminiModel]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-studio-panel border border-studio-border rounded-xl shadow-2xl overflow-hidden">
        <div className="px-4 py-3 border-b border-studio-border flex items-center justify-between">
          <div className="flex items-center gap-2">
            <KeyRound className="w-4 h-4 text-studio-blue" />
            <h2 className="text-sm font-semibold text-studio-text">
              {isKh ? "ការកំណត់ Gemini API Key" : "Gemini API Settings"}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-studio-muted hover:text-studio-text"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 space-y-4">
          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-studio-text">
              Google Gemini API Key
            </label>
            <input
              type="password"
              value={draftKey}
              onChange={(e) => setDraftKey(e.target.value)}
              placeholder="AIzaSy..."
              className="w-full px-3 py-2 rounded-xl text-xs bg-[var(--input-bg)] border border-studio-border text-studio-text focus:outline-none focus:border-studio-blue"
            />
            <p className="text-[11px] text-studio-muted">
              {isKh
                ? "រក្សាទុកក្នុង Browser (localStorage) របស់អ្នកប៉ុណ្ណោះ។"
                : "Stored locally in your browser (localStorage) and sent only when translating."}
            </p>
          </div>

          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-studio-text">
              Gemini Model
            </label>
            <select
              value={draftModel}
              onChange={(e) => setDraftModel(e.target.value)}
              className="w-full px-3 py-2 rounded-xl text-xs bg-[var(--input-bg)] border border-studio-border text-studio-text focus:outline-none focus:border-studio-blue"
            >
              <option value="gemini-3.8-flash">
                gemini-3.8-flash (Fast & Natural - Recommended)
              </option>
              <option value="gemini-3.8-pro">
                gemini-3.8-pro (Deep Drama Context)
              </option>
            </select>
          </div>
        </div>

        <div className="px-4 py-3 border-t border-studio-border flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="px-3.5 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text"
          >
            {isKh ? "បោះបង់" : "Cancel"}
          </button>
          <button
            type="button"
            onClick={() => {
              onSave({ apiKey: draftKey.trim(), geminiModel: draftModel });
              onClose();
            }}
            className="px-4 py-1.5 rounded-xl text-xs font-semibold bg-studio-emerald hover:bg-studio-emerald-hover text-white"
          >
            {isKh ? "រក្សាទុក" : "Save Settings"}
          </button>
        </div>
      </div>
    </div>
  );
}

function CopyChipButton({ text, label }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Fallback ignored
    }
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-medium bg-studio-elevated border border-studio-border text-studio-text hover:border-studio-emerald shrink-0"
    >
      {copied ? (
        <>
          <Check className="w-3 h-3 text-studio-emerald" />
          <span className="text-studio-emerald">Copied</span>
        </>
      ) : (
        <>
          <Copy className="w-3 h-3 text-studio-muted" />
          <span>{label || "Copy"}</span>
        </>
      )}
    </button>
  );
}

export function ViralMetaContent({ viralMeta, isGenerating, onRegenerate, langMode }) {
  const isKh = langMode === "km";

  if (isGenerating) {
    return (
      <div className="p-3 rounded-xl bg-studio-elevated border border-studio-border flex items-center gap-2 text-xs text-studio-blue">
        <Loader2 className="w-4 h-4 animate-spin" />
        <span>
          {isKh
            ? "កំពុងបង្កើតចំណងជើង Viral, Caption និង Hashtags..."
            : "Generating viral Khmer hooks, caption & hashtags..."}
        </span>
      </div>
    );
  }

  if (!viralMeta) return null;

  const hashtagsText = (viralMeta.hashtags || []).join(" ");

  return (
    <div className="p-3 rounded-xl bg-studio-elevated border border-studio-border space-y-3 text-xs">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 font-semibold text-amber-300">
          <Flame className="w-4 h-4" />
          <span>
            {isKh
              ? "ចំណងជើង Viral, Caption & Hashtags"
              : "AI Viral Hooks, Caption & Hashtags"}
          </span>
        </div>
        {onRegenerate && (
          <button
            type="button"
            onClick={onRegenerate}
            className="text-[11px] text-studio-blue hover:underline"
          >
            {isKh ? "បង្កើតម្ដងទៀត" : "Regenerate"}
          </button>
        )}
      </div>

      {/* 3 Viral Hooks */}
      <div className="space-y-1.5">
        <p className="text-[11px] font-medium text-studio-muted">
          {isKh ? "៣ ចំណងជើងទាក់ទាញ (Hooks)" : "3 Viral Khmer Hooks"}
        </p>
        {(viralMeta.hooks || []).map((hook, idx) => (
          <div
            key={idx}
            className="flex items-center justify-between gap-2 p-2 rounded-lg bg-[var(--input-bg)] border border-studio-border"
          >
            <span className="font-khmer text-studio-text leading-relaxed">
              {hook}
            </span>
            <CopyChipButton text={hook} />
          </div>
        ))}
      </div>

      {/* Social Caption */}
      <div className="space-y-1">
        <div className="flex items-center justify-between">
          <p className="text-[11px] font-medium text-studio-muted">
            {isKh ? "ខ្លឹមសារបង្ហោះ (Post Caption)" : "Post Caption"}
          </p>
          <CopyChipButton text={viralMeta.caption || ""} />
        </div>
        <div className="p-2 rounded-lg bg-[var(--input-bg)] border border-studio-border font-khmer text-studio-text whitespace-pre-line leading-relaxed">
          {viralMeta.caption}
        </div>
      </div>

      {/* Hashtags */}
      <div className="space-y-1">
        <div className="flex items-center justify-between">
          <p className="text-[11px] font-medium text-studio-muted">Hashtags</p>
          <CopyChipButton text={hashtagsText} />
        </div>
        <div className="p-2 rounded-lg bg-[var(--input-bg)] border border-studio-border text-studio-blue break-words">
          {hashtagsText}
        </div>
      </div>
    </div>
  );
}

export function ViralMetaModal({
  isOpen,
  onClose,
  viralMeta,
  isGenerating,
  onRegenerate,
  langMode,
}) {
  const isKh = langMode === "km";
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-xl bg-studio-panel border border-studio-border rounded-xl shadow-2xl overflow-hidden max-h-[88vh] flex flex-col">
        <div className="px-4 py-3 border-b border-studio-border flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2 text-amber-300">
            <Flame className="w-4 h-4" />
            <h2 className="text-sm font-semibold text-studio-text">
              {isKh
                ? "បង្កើត Caption & Hashtags សម្រាប់បង្ហោះ"
                : "AI Viral Title, Caption & Hashtag Generator"}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-studio-muted hover:text-studio-text"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-4 overflow-y-auto">
          <ViralMetaContent
            viralMeta={viralMeta}
            isGenerating={isGenerating}
            onRegenerate={onRegenerate}
            langMode={langMode}
          />
        </div>
        <div className="px-4 py-3 border-t border-studio-border flex justify-end shrink-0">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text"
          >
            {isKh ? "បិទ" : "Close"}
          </button>
        </div>
      </div>
    </div>
  );
}

export function RenderResultModal({
  result,
  onClose,
  viralMeta,
  isGeneratingViral,
  onGenerateViralMeta,
  langMode,
}) {
  const isKh = langMode === "km";
  if (!result) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-2xl bg-studio-panel border border-studio-border rounded-xl shadow-2xl overflow-hidden max-h-[90vh] flex flex-col">
        <div className="px-4 py-3 border-b border-studio-border flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2 text-studio-emerald">
            <CheckCircle2 className="w-4 h-4" />
            <h2 className="text-sm font-semibold text-studio-text">
              {isKh ? "វីដេអូ MP4 រួចរាល់ហើយ!" : "MP4 Render Complete"}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-studio-muted hover:text-studio-text"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 space-y-3 overflow-y-auto">
          <video
            src={result.download_url}
            controls
            className="w-full rounded-xl bg-black max-h-64"
          />
          <div className="flex items-center justify-between text-xs text-studio-muted">
            <span>{result.filename}</span>
            <span>{result.duration_sec}s</span>
          </div>

          <ViralMetaContent
            viralMeta={viralMeta}
            isGenerating={isGeneratingViral}
            onRegenerate={onGenerateViralMeta}
            langMode={langMode}
          />
        </div>

        <div className="px-4 py-3 border-t border-studio-border flex justify-end gap-2 shrink-0">
          <button
            type="button"
            onClick={onClose}
            className="px-3.5 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text"
          >
            {isKh ? "បិទ" : "Close"}
          </button>
          <a
            href={result.download_url}
            download={result.filename}
            className="flex items-center gap-1.5 px-4 py-1.5 rounded-xl text-xs font-semibold bg-studio-emerald hover:bg-studio-emerald-hover text-white"
          >
            <Download className="w-3.5 h-3.5" />
            <span>{isKh ? "ទាញយក MP4" : "Download MP4"}</span>
          </a>
        </div>
      </div>
    </div>
  );
}

export function LicenseGateModal({
  isOpen,
  onClose,
  licenseStatus,
  onVerifyLicense,
  isVerifying,
  errorMessage,
  langMode,
}) {
  const [draftKey, setDraftKey] = useState("");
  const isKh = langMode === "km";

  if (!isOpen) return null;

  const isLocked = !licenseStatus?.licensed;

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-studio-panel border border-studio-border rounded-xl shadow-2xl overflow-hidden">
        <div className="px-4 py-3 border-b border-studio-border flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-studio-emerald" />
            <h2 className="text-sm font-semibold text-studio-text">
              {isKh ? "អាជ្ញាប័ណ្ណ VoxaKH Studio Pro" : "VoxaKH Studio Pro License"}
            </h2>
          </div>
          {!isLocked && (
            <button
              type="button"
              onClick={onClose}
              className="text-studio-muted hover:text-studio-text"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        <div className="p-4 space-y-4">
          <div className="p-3 rounded-xl bg-studio-elevated border border-studio-border text-xs space-y-1">
            <div className="flex items-center justify-between">
              <span className="text-studio-muted">
                {isKh ? "ស្ថានភាព:" : "Status:"}
              </span>
              <span
                className={
                  licenseStatus?.licensed
                    ? "text-studio-emerald font-semibold"
                    : "text-amber-400 font-semibold"
                }
              >
                {licenseStatus?.bypass
                  ? isKh
                    ? "Dev Bypass (សាកល្បង)"
                    : "Dev Bypass Active"
                  : licenseStatus?.licensed
                  ? `${licenseStatus.plan || "Pro"} (${isKh ? "ដំណើរការ" : "Active"})`
                  : isKh
                  ? "មិនទាន់បានបើកដំណើរការ"
                  : "Activation Required"}
              </span>
            </div>
            {licenseStatus?.device_id && (
              <div className="flex items-center justify-between">
                <span className="text-studio-muted">Device ID:</span>
                <span className="font-mono text-[11px] text-studio-text">
                  {licenseStatus.device_id}
                </span>
              </div>
            )}
            {licenseStatus?.license_key && (
              <div className="flex items-center justify-between">
                <span className="text-studio-muted">Key:</span>
                <span className="font-mono text-[11px] text-studio-emerald">
                  {licenseStatus.license_key}
                </span>
              </div>
            )}
          </div>

          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-studio-text">
              {isKh ? "បញ្ចូលលេខកូដអាជ្ញាប័ណ្ណ (License Key)" : "Enter License Key"}
            </label>
            <input
              type="text"
              value={draftKey}
              onChange={(e) => setDraftKey(e.target.value.toUpperCase())}
              placeholder="VOXAKH-XXXX-XXXX-XXXX"
              className="w-full px-3 py-2 rounded-xl text-xs font-mono bg-[var(--input-bg)] border border-studio-border text-studio-text focus:outline-none focus:border-studio-emerald"
            />
            <p className="text-[11px] text-studio-muted">
              {isKh
                ? "ភ្ជាប់អាជ្ញាប័ណ្ណជាមួយម៉ាស៊ីននេះតាមរយៈ Supabase (គម្រោងប្រចាំខែ ឬ ពេញមួយជីវិត)។"
                : "Binds cleanly to this computer via Supabase (Monthly $5-$10 or Lifetime $25-$35)."}
            </p>
          </div>

          {errorMessage && (
            <div className="px-3 py-2 rounded-xl bg-red-500/10 border border-red-500/40 text-red-400 text-xs">
              {errorMessage}
            </div>
          )}
        </div>

        <div className="px-4 py-3 border-t border-studio-border flex justify-end gap-2">
          {!isLocked && (
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text"
            >
              {isKh ? "បិទ" : "Close"}
            </button>
          )}
          <button
            type="button"
            disabled={!draftKey.trim() || isVerifying}
            onClick={() => onVerifyLicense(draftKey.trim())}
            className="flex items-center gap-1.5 px-4 py-1.5 rounded-xl text-xs font-semibold bg-studio-emerald hover:bg-studio-emerald-hover disabled:opacity-50 text-white"
          >
            {isVerifying && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            <span>
              {isVerifying
                ? isKh
                  ? "កំពុងផ្ទៀងផ្ទាត់..."
                  : "Verifying..."
                : isKh
                ? "បើកដំណើរការអាជ្ញាប័ណ្ណ"
                : "Activate License"}
            </span>
          </button>
        </div>
      </div>
    </div>
  );
}
