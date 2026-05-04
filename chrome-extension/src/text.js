export function normalizeSubtitleText(text) {
  return String(text || "")
    .replace(/<[^>]+>/g, "")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/\s+/g, " ")
    .trim();
}

export function sanitizeFilenamePart(value, fallback = "youtube", maxLength = 120) {
  const sanitized = String(value || "")
    .replace(/[<>:"/\\|?*\x00-\x1f]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/[. ]+$/g, "");
  const result = sanitized || fallback;
  return result.slice(0, maxLength).replace(/[. ]+$/g, "") || fallback;
}

export function cueRefText(ids) {
  if (!ids || ids.length === 0) return "-";
  if (ids.length === 1) return String(ids[0]);
  const first = ids[0];
  const last = ids[ids.length - 1];
  const continuous = ids.every((id, index) => id === first + index);
  return continuous ? `${first}-${last}` : ids.join(", ");
}

export function splitTextForSrt(text, maxLineLength = 44) {
  const words = String(text || "").split(/\s+/).filter(Boolean);
  const lines = [];
  let current = "";

  for (const word of words) {
    const next = current ? `${current} ${word}` : word;
    if (next.length > maxLineLength && current) {
      lines.push(current);
      current = word;
    } else {
      current = next;
    }
  }

  if (current) lines.push(current);
  return lines.length ? lines : [String(text || "")];
}
