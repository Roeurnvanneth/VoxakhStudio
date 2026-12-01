/**
 * Client-side SRT parsing and timestamp formatting utilities.
 */

export function srtTimestampToMs(ts) {
  const cleaned = ts.trim().replace(".", ",");
  const match = cleaned.match(/^(\d{1,2}):(\d{2}):(\d{2}),(\d{1,3})$/);
  if (!match) return 0;
  const [, h, m, s, ms] = match;
  return (
    Number(h) * 3600000 +
    Number(m) * 60000 +
    Number(s) * 1000 +
    Number(ms.padEnd(3, "0"))
  );
}

export function msToSrtTimestamp(ms) {
  const safe = Math.max(0, Math.round(ms));
  const h = Math.floor(safe / 3600000);
  const m = Math.floor((safe % 3600000) / 60000);
  const s = Math.floor((safe % 60000) / 1000);
  const rem = safe % 1000;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(
    s
  ).padStart(2, "0")},${String(rem).padStart(3, "0")}`;
}

export function msToClock(ms) {
  const totalSec = Math.max(0, ms / 1000);
  const m = Math.floor(totalSec / 60);
  const s = Math.floor(totalSec % 60);
  const tenths = Math.floor((totalSec * 10) % 10);
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}.${tenths}`;
}

export function parseSrtFile(content, defaultVoice = "km-KH-PisethNeural") {
  const normalized = content.replace(/\r\n/g, "\n").replace(/\r/g, "\n").trim();
  if (!normalized) return [];

  const blocks = normalized.split(/\n{2,}/);
  const lines = [];

  for (const block of blocks) {
    const rawRows = block
      .split("\n")
      .map((r) => r.trim())
      .filter(Boolean);
    if (rawRows.length < 2) continue;

    let timeLineIdx = rawRows.findIndex((r) => r.includes("-->"));
    if (timeLineIdx === -1) continue;

    const [rawStart, rawEnd] = rawRows[timeLineIdx].split("-->").map((s) => s.trim());
    const startMs = srtTimestampToMs(rawStart);
    const endMs = Math.max(startMs + 200, srtTimestampToMs(rawEnd.split(" ")[0]));
    const text = rawRows.slice(timeLineIdx + 1).join(" ").trim();
    if (!text) continue;

    const nextId = lines.length + 1;
    lines.push({
      id: nextId,
      start_ms: startMs,
      end_ms: endMs,
      start_srt: msToSrtTimestamp(startMs),
      end_srt: msToSrtTimestamp(endMs),
      original_text: text,
      khmer_text: "",
      voice: defaultVoice,
      speaker_gender: "unknown",
      audio_url: null,
      audio_duration_ms: null,
      applied_speed: null,
    });
  }

  return lines;
}
