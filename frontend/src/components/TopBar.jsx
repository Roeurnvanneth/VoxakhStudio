import React from "react";
import { Film, KeyRound, Moon, Sun, Download, Languages, Loader2, ShieldCheck, Layers } from "lucide-react";

export default function TopBar({
  activeTab,
  onChangeTab,
  batchRunningCount,
  theme,
  onToggleTheme,
  langMode,
  onToggleLangMode,
  hasApiKey,
  onOpenSettings,
  licenseStatus,
  onOpenLicense,
  onRender,
  isRendering,
  canRender,
}) {
  const isKh = langMode === "km";

  return (
    <header className="h-14 px-4 flex items-center justify-between bg-studio-panel border-b border-studio-border shrink-0">
      {/* Brand Logo & Title */}
      <div className="flex items-center gap-3">
        <div className="w-9 h-9 rounded-xl bg-studio-emerald/15 border border-studio-emerald/40 flex items-center justify-center text-studio-emerald">
          <Film className="w-5 h-5" />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-base font-bold tracking-tight text-studio-text leading-none">
              VoxaKH Studio
            </h1>
            <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-studio-blue/15 text-studio-blue border border-studio-blue/30">
              AI Dubbing
            </span>
          </div>
          <p className="text-xs text-studio-muted mt-0.5">
            {isKh
              ? "កម្មវិធីបកប្រែរឿង និងបញ្ចូលសំឡេងខ្មែរ AI"
              : "Drama Translation & Khmer AI Voiceover Studio"}
          </p>
        </div>

        {/* Workspace Navigation Tabs: Studio vs Batch Queue */}
        <div className="ml-3 inline-flex rounded-xl bg-studio-elevated border border-studio-border p-0.5 text-xs">
          <button
            type="button"
            onClick={() => onChangeTab("studio")}
            className={`px-3 py-1 rounded-lg font-medium transition-colors ${
              activeTab === "studio"
                ? "bg-studio-emerald text-white"
                : "text-studio-muted hover:text-studio-text"
            }`}
          >
            {isKh ? "ស្ទូឌីយ៉ូ (Studio)" : "Studio"}
          </button>
          <button
            type="button"
            onClick={() => onChangeTab("batch")}
            className={`flex items-center gap-1.5 px-3 py-1 rounded-lg font-medium transition-colors ${
              activeTab === "batch"
                ? "bg-studio-blue text-white"
                : "text-studio-muted hover:text-studio-text"
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            <span>{isKh ? "Batch Queue (ច្រើនភាគ)" : "Batch Queue (ច្រើនភាគ)"}</span>
            {batchRunningCount > 0 && (
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-black/30">
                {batchRunningCount}
              </span>
            )}
          </button>
        </div>
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-2.5">
        {/* Bilingual UI Toggle */}
        <button
          type="button"
          onClick={onToggleLangMode}
          title="Switch English / Khmer UI Labels"
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text hover:border-studio-muted transition-colors"
        >
          <Languages className="w-3.5 h-3.5 text-studio-blue" />
          <span>{isKh ? "ខ្មែរ / EN" : "EN / ខ្មែរ"}</span>
        </button>

        {/* 1-Click Eye-Care Theme Toggle */}
        <button
          type="button"
          onClick={onToggleTheme}
          title={
            theme === "dark"
              ? "Switch to Warm Light Mode"
              : "Switch to Soft Dark Mode"
          }
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text hover:border-studio-muted transition-colors"
        >
          {theme === "dark" ? (
            <>
              <Sun className="w-3.5 h-3.5 text-amber-400" />
              <span className="hidden sm:inline">
                {isKh ? "ពន្លឺកក់ក្ដៅ" : "Warm Light"}
              </span>
            </>
          ) : (
            <>
              <Moon className="w-3.5 h-3.5 text-studio-blue" />
              <span className="hidden sm:inline">
                {isKh ? "ងងឹតថ្នមភ្នែក" : "Soft Dark"}
              </span>
            </>
          )}
        </button>

        {/* License Status Button */}
        <button
          type="button"
          onClick={onOpenLicense}
          title="View or activate VoxaKH Studio Pro license"
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text hover:border-studio-emerald transition-colors"
        >
          <ShieldCheck
            className={`w-3.5 h-3.5 ${
              licenseStatus?.licensed ? "text-studio-emerald" : "text-amber-400"
            }`}
          />
          <span className="hidden md:inline">
            {licenseStatus?.bypass
              ? isKh
                ? "សាកល្បង (Dev)"
                : "Pro (Dev)"
              : licenseStatus?.licensed
              ? isKh
                ? "អាជ្ញាប័ណ្ណ Pro"
                : "Pro Licensed"
              : isKh
              ? "បើកអាជ្ញាប័ណ្ណ"
              : "Activate Key"}
          </span>
        </button>

        {/* Gemini API Key Settings */}
        <button
          type="button"
          onClick={onOpenSettings}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-studio-elevated border border-studio-border text-studio-text hover:border-studio-blue transition-colors"
        >
          <KeyRound
            className={`w-3.5 h-3.5 ${
              hasApiKey ? "text-studio-emerald" : "text-amber-400"
            }`}
          />
          <span>{isKh ? "កំណត់ Gemini API" : "Gemini API Key"}</span>
        </button>

        {/* Render & Export MP4 */}
        <button
          type="button"
          onClick={onRender}
          disabled={!canRender || isRendering}
          className="flex items-center gap-2 px-4 py-1.5 rounded-xl text-xs font-semibold bg-studio-emerald hover:bg-studio-emerald-hover disabled:opacity-50 disabled:cursor-not-allowed text-white shadow-sm transition-colors"
        >
          {isRendering ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>{isKh ? "កំពុងផលិត MP4..." : "Rendering MP4..."}</span>
            </>
          ) : (
            <>
              <Download className="w-4 h-4" />
              <span>{isKh ? "ផលិត និងនាំចេញ MP4" : "Render & Export MP4"}</span>
            </>
          )}
        </button>
      </div>
    </header>
  );
}
