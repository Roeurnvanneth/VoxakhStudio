/**
 * API client for VoxaKH Studio FastAPI backend.
 */

function formatErrorDetail(detail, fallbackText, status) {
  if (Array.isArray(detail)) {
    const parts = detail.map((item) => {
      if (item && typeof item === "object") {
        const loc = Array.isArray(item.loc) ? item.loc.join(".") : "";
        return loc ? `${loc}: ${item.msg || JSON.stringify(item)}` : item.msg || JSON.stringify(item);
      }
      return String(item);
    });
    return parts.join("; ");
  }
  if (detail && typeof detail === "object") {
    return JSON.stringify(detail);
  }
  return detail || fallbackText || `Request failed (${status})`;
}

async function requestJson(url, options = {}) {
  let res;
  try {
    res = await fetch(url, options);
  } catch (err) {
    throw new Error(
      `Network error contacting backend (${err?.message || "Failed to fetch"}). Make sure the FastAPI server is running.`
    );
  }

  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }

  if (!res.ok) {
    throw new Error(formatErrorDetail(data?.detail, text, res.status));
  }
  return data;
}

export async function uploadVideoFile(file) {
  const formData = new FormData();
  formData.append("file", file);
  return requestJson("/api/videos/upload", {
    method: "POST",
    body: formData,
  });
}

export async function extractSubtitlesApi({ videoId, language, modelSize }) {
  return requestJson("/api/subtitles/extract", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      video_id: videoId,
      language: language || null,
      model_size: modelSize || null,
    }),
  });
}

export async function translateSubtitlesApi({ lines, apiKey, model }) {
  return requestJson("/api/subtitles/translate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      lines,
      api_key: apiKey || null,
      model: model || null,
    }),
  });
}

export async function generateLineTtsApi({
  videoId,
  line,
  nextStartMs,
  ratePercent,
  pitchHz,
  autoFit,
}) {
  return requestJson("/api/tts/line", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      video_id: videoId,
      line,
      next_start_ms: nextStartMs ?? null,
      rate_percent: ratePercent,
      pitch_hz: pitchHz,
      auto_fit: autoFit,
    }),
  });
}

export async function generateBatchTtsApi({
  videoId,
  lines,
  ratePercent,
  pitchHz,
  autoFit,
}) {
  return requestJson("/api/tts/batch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      video_id: videoId,
      lines,
      rate_percent: ratePercent,
      pitch_hz: pitchHz,
      auto_fit: autoFit,
    }),
  });
}

export async function renderFinalMp4Api(payload) {
  return requestJson("/api/render", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function separateVocalsApi({ videoId }) {
  return requestJson("/api/audio/separate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ video_id: videoId }),
  });
}

export async function generateRecapApi({
  lines,
  videoDurationMs,
  apiKey,
  model,
  narratorVoice,
  targetSegments = 6,
}) {
  return requestJson("/api/subtitles/recap", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      lines,
      video_duration_ms: videoDurationMs ?? null,
      api_key: apiKey || null,
      model: model || null,
      narrator_voice: narratorVoice || "km-KH-PisethNeural",
      target_segments: targetSegments,
    }),
  });
}

export async function getLicenseStatusApi() {
  return requestJson("/api/license/status");
}

export async function verifyLicenseApi({ licenseKey, deviceId }) {
  return requestJson("/api/license/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      license_key: licenseKey,
      device_id: deviceId || null,
    }),
  });
}

export async function uploadAssetApi(file, assetType) {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("asset_type", assetType);
  return requestJson("/api/media/upload-asset", {
    method: "POST",
    body: formData,
  });
}

export async function generateViralMetaApi({ lines, apiKey, model, videoTitle }) {
  return requestJson("/api/subtitles/viral-meta", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      lines,
      api_key: apiKey || null,
      model: model || null,
      video_title: videoTitle || null,
    }),
  });
}

export async function startBatchApi(payload) {
  return requestJson("/api/batch/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function getBatchStatusApi(batchId = null) {
  const qs = batchId ? `?batch_id=${encodeURIComponent(batchId)}` : "";
  return requestJson(`/api/batch/status${qs}`);
}

export async function cancelBatchApi(batchId = null) {
  return requestJson("/api/batch/cancel", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ batch_id: batchId }),
  });
}
