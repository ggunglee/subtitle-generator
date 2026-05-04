import { normalizeSubtitleText } from "./text.js";

const SENTENCE_FINAL = /[.!?。！？…]["')\]]?$/;

export function filterByTimeRange(segments, startSec, endSec) {
  return segments.filter((segment) => {
    if (startSec != null && segment.endSec < startSec) return false;
    if (endSec != null && segment.startSec > endSec) return false;
    return true;
  });
}

export function normalizeSegments(segments) {
  const normalized = [];
  let previousText = "";

  for (const segment of segments) {
    const sourceTextDisplay = normalizeSubtitleText(segment.sourceTextDisplay || segment.sourceTextRaw);
    if (!sourceTextDisplay) continue;
    if (sourceTextDisplay === previousText) continue;
    previousText = sourceTextDisplay;
    normalized.push({
      ...segment,
      sourceTextDisplay
    });
  }

  return normalized;
}

export function applyOutputMode(segments, outputMode, settings) {
  if (outputMode === "sentence_grouped") {
    return groupSegments(segments, settings);
  }
  if (outputMode === "plain_text") {
    return segments.map((segment) => ({ ...segment, mode: "plain_text" }));
  }
  return segments.map((segment) => ({ ...segment, mode: "raw_cue" }));
}

export function groupSegments(segments, settings) {
  const groups = [];
  let current = null;

  for (const segment of segments) {
    if (!current) {
      current = cloneAsGroup(segment);
      continue;
    }

    const gap = segment.startSec - current.endSec;
    const mergedText = `${current.sourceTextDisplay} ${segment.sourceTextDisplay}`.trim();
    const mergedDuration = segment.endSec - current.startSec;
    const shouldMerge =
      gap <= settings.groupGapSec &&
      mergedDuration <= settings.groupMaxDurationSec &&
      mergedText.length <= settings.groupMaxChars &&
      !SENTENCE_FINAL.test(current.sourceTextDisplay);

    if (shouldMerge) {
      current.endSec = segment.endSec;
      current.sourceTextRaw = `${current.sourceTextRaw} ${segment.sourceTextRaw}`.trim();
      current.sourceTextDisplay = mergedText;
      current.sourceCueIds.push(...segment.sourceCueIds);
    } else {
      groups.push(current);
      current = cloneAsGroup(segment);
    }
  }

  if (current) groups.push(current);
  return groups.map((segment, index) => ({
    ...segment,
    segmentId: index + 1,
    mode: "sentence_grouped"
  }));
}

function cloneAsGroup(segment) {
  return {
    ...segment,
    sourceCueIds: [...segment.sourceCueIds],
    mode: "sentence_grouped"
  };
}
