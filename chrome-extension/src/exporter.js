import { OUTPUT_MODES, TRANSLATION_MODES } from "./models.js";
import { bracketRange, srtRange } from "./time.js";
import { cueRefText, sanitizeFilenamePart } from "./text.js";

export function buildFilename(title, outputMode, translationMode, exportFormat) {
  const safeTitle = sanitizeFilenamePart(title);
  const modeLabel = OUTPUT_MODES[outputMode] || outputMode;
  const translationLabel = TRANSLATION_MODES[translationMode] || translationMode;
  return `${safeTitle}_${modeLabel}_${translationLabel}.${exportFormat}`;
}

export function renderExport(segments, options) {
  if (options.exportFormat === "srt") {
    return renderSrt(segments, options);
  }
  return renderTxt(segments, options);
}

function renderTxt(segments, options) {
  return segments
    .map((segment) => segmentLines(segment, options).join("\n"))
    .filter(Boolean)
    .join("\n\n")
    .trim() + "\n";
}

function renderSrt(segments, options) {
  const timings = nonOverlappingTimings(segments);
  return segments
    .map((segment, index) => {
      const lines = segmentLines(segment, options).filter((line) => !line.startsWith("["));
      if (!lines.length) return "";
      const [startSec, endSec] = timings[index];
      return [String(index + 1), srtRange(startSec, endSec), ...lines].join("\n");
    })
    .filter(Boolean)
    .join("\n\n")
    .trim() + "\n";
}

function nonOverlappingTimings(segments) {
  const minGapSec = 0.001;
  return segments.map((segment, index) => {
    const startSec = Math.max(0, Number(segment.startSec) || 0);
    let endSec = Math.max(startSec + minGapSec, Number(segment.endSec) || startSec);
    const next = segments[index + 1];

    if (next) {
      const nextStartSec = Math.max(0, Number(next.startSec) || 0);
      if (endSec >= nextStartSec) {
        const adjustedEnd = nextStartSec - minGapSec;
        endSec = adjustedEnd > startSec ? adjustedEnd : startSec;
      }
    }

    return [startSec, endSec];
  });
}

function segmentLines(segment, options) {
  const lines = [];
  if (options.outputMode !== "plain_text") {
    lines.push(bracketRange(segment.startSec, segment.endSec));
  }

  if (options.outputMode === "sentence_grouped") {
    lines.push(`source cue ids: ${cueRefText(segment.sourceCueIds)}`);
  }

  const source = String(segment.sourceTextDisplay || "").trim();
  const ko = String(segment.koText || "").trim();

  if (options.translationMode === "source_only") {
    lines.push(source);
  } else if (options.translationMode === "korean_only") {
    if (ko) lines.push(ko);
  } else if (options.translationMode === "bilingual_source_ko") {
    if (options.outputMode === "sentence_grouped") {
      lines.push(`source: ${source}`);
      lines.push(`ko: ${ko}`);
    } else {
      lines.push(source);
      lines.push(ko);
    }
  }

  return lines.filter((line) => line !== "");
}
