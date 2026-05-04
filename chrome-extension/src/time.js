export function formatTimestamp(seconds, comma = false) {
  const safe = Math.max(0, Number(seconds) || 0);
  const hours = Math.floor(safe / 3600);
  const minutes = Math.floor((safe % 3600) / 60);
  const secs = Math.floor(safe % 60);
  const millis = Math.round((safe - Math.floor(safe)) * 1000);
  const separator = comma ? "," : ".";
  return `${pad(hours)}:${pad(minutes)}:${pad(secs)}${separator}${String(millis).padStart(3, "0")}`;
}

export function bracketRange(startSec, endSec) {
  return `[${formatTimestamp(startSec)} --> ${formatTimestamp(endSec)}]`;
}

export function srtRange(startSec, endSec) {
  return `${formatTimestamp(startSec, true)} --> ${formatTimestamp(endSec, true)}`;
}

export function parseTime(value) {
  const trimmed = String(value || "").trim();
  if (!trimmed) return null;

  const parts = trimmed.split(":").map((part) => part.trim());
  if (parts.some((part) => part === "")) {
    throw new Error(`잘못된 시간 형식입니다: ${value}`);
  }

  if (parts.length === 1) return Number(parts[0]);
  if (parts.length === 2) return Number(parts[0]) * 60 + Number(parts[1]);
  if (parts.length === 3) return Number(parts[0]) * 3600 + Number(parts[1]) * 60 + Number(parts[2]);
  throw new Error(`잘못된 시간 형식입니다: ${value}`);
}

function pad(value) {
  return String(value).padStart(2, "0");
}
