import { normalizeSubtitleText } from "./text.js";

export function extractVideoId(url) {
  const parsed = new URL(url);
  if (parsed.hostname.includes("youtu.be")) {
    return parsed.pathname.split("/").filter(Boolean)[0] || "";
  }
  if (parsed.pathname === "/watch") {
    return parsed.searchParams.get("v") || "";
  }
  if (parsed.pathname.startsWith("/shorts/") || parsed.pathname.startsWith("/embed/")) {
    return parsed.pathname.split("/").filter(Boolean)[1] || "";
  }
  return "";
}

export async function getVideoInfo(tabUrl) {
  const videoId = extractVideoId(tabUrl);
  if (!videoId) {
    throw new Error("현재 탭이 YouTube 영상 페이지가 아닙니다.");
  }

  const html = await fetchWatchHtml(videoId);
  const playerResponse = extractPlayerResponse(html);
  const title = playerResponse?.videoDetails?.title || videoId;
  const tracks = addTimedTextFallbackTracks(videoId, extractCaptionTracks(playerResponse));

  return {
    videoId,
    title,
    tracks
  };
}

export function videoInfoFromPlayerResponse(tabUrl, playerResponse) {
  const videoId = extractVideoId(tabUrl);
  if (!videoId) {
    throw new Error("현재 탭이 YouTube 영상 페이지가 아닙니다.");
  }

  const title = playerResponse?.videoDetails?.title || videoId;
  return {
    videoId,
    title,
    tracks: addTimedTextFallbackTracks(videoId, extractCaptionTracks(playerResponse))
  };
}

export async function fetchSubtitleSegments(track, fetchText = fetchSubtitleText) {
  const attempts = [
    { format: "json3", parser: parseJson3Segments },
    { format: "srv3", parser: parseXmlSegments },
    { format: "srv2", parser: parseXmlSegments },
    { format: "srv1", parser: parseXmlSegments },
    { format: null, parser: parseXmlSegments },
    { format: "vtt", parser: parseVttSegments },
    { format: "ttml", parser: parseTtmlSegments }
  ];
  const errors = [];

  for (const attempt of attempts) {
    try {
      const text = await fetchText(track, attempt.format);
      if (!text.trim()) {
        throw new Error(`${attempt.format || "default"} 응답이 비어 있습니다.`);
      }
      const segments = attempt.parser(text);
      if (segments.length) {
        return clampSegmentEndsToNextStarts(segments);
      }
      throw new Error(`${attempt.format || "default"} 자막 내용이 비어 있습니다.`);
    } catch (error) {
      errors.push(error.message || String(error));
    }
  }

  throw new Error(`자막 다운로드 실패: ${errors.join(" / ")}`);
}

function clampSegmentEndsToNextStarts(segments) {
  return segments.map((segment, index) => {
    const next = segments[index + 1];
    if (!next) return segment;

    const startSec = Math.max(0, Number(segment.startSec) || 0);
    const nextStartSec = Math.max(0, Number(next.startSec) || 0);
    const endSec = Math.max(startSec, Math.min(Number(segment.endSec) || startSec, nextStartSec));
    return {
      ...segment,
      startSec,
      endSec
    };
  });
}

async function fetchSubtitleText(track, format) {
  const url = buildSubtitleUrl(track, format);
  const response = await fetch(url, {
    credentials: "include"
  });
  if (!response.ok) {
    throw new Error(`${format || "default"} HTTP ${response.status}`);
  }
  return response.text();
}

export function buildSubtitleUrl(track, format) {
  const url = new URL(String(track.baseUrl).replaceAll("&amp;", "&"));
  if (format) {
    url.searchParams.set("fmt", format);
  } else {
    url.searchParams.delete("fmt");
  }
  return url.toString();
}

function parseJson3Segments(responseText) {
  let payload;
  try {
    payload = JSON.parse(responseText);
  } catch (error) {
    throw new Error(`json3 파싱 실패: ${error.message}`);
  }

  const events = Array.isArray(payload.events) ? payload.events : [];
  const segments = [];

  for (const event of events) {
    if (!event.segs || event.tStartMs == null) continue;
    const rawText = event.segs.map((seg) => seg.utf8 || "").join("");
    const displayText = normalizeSubtitleText(rawText);
    if (!displayText) continue;

    const startSec = Number(event.tStartMs) / 1000;
    const durationSec = Number(event.dDurationMs || 0) / 1000;
    const endSec = startSec + Math.max(durationSec, 0.001);
    const id = segments.length + 1;
    segments.push({
      segmentId: id,
      startSec,
      endSec,
      sourceTextRaw: rawText,
      sourceTextDisplay: displayText,
      koText: "",
      sourceCueIds: [id],
      mode: "raw_cue"
    });
  }

  return segments;
}

function parseXmlSegments(xmlText) {
  const matches = [...xmlText.matchAll(/<text\b([^>]*)>([\s\S]*?)<\/text>/gi)];
  const segments = matches
    .map((match, index) => {
      const attributes = match[1] || "";
      const startSec = Number(readXmlAttribute(attributes, "start") || 0);
      const durationSec = Number(readXmlAttribute(attributes, "dur") || 0);
      const rawText = match[2] || "";
      const displayText = normalizeSubtitleText(rawText);
      if (!displayText) return null;
      const id = index + 1;
      return {
        segmentId: id,
        startSec,
        endSec: startSec + Math.max(durationSec, 0.001),
        sourceTextRaw: rawText,
        sourceTextDisplay: displayText,
        koText: "",
        sourceCueIds: [id],
        mode: "raw_cue"
      };
    })
    .filter(Boolean);

  return segments;
}

function readXmlAttribute(attributes, name) {
  const pattern = new RegExp(`${name}="([^"]*)"`);
  return attributes.match(pattern)?.[1] || "";
}

function parseVttSegments(vttText) {
  const blocks = vttText
    .replace(/\r/g, "")
    .split(/\n\n+/)
    .map((block) => block.trim())
    .filter(Boolean);
  const segments = [];

  for (const block of blocks) {
    if (block === "WEBVTT" || block.startsWith("Kind:") || block.startsWith("Language:")) continue;
    const lines = block.split("\n").filter(Boolean);
    const timeLineIndex = lines.findIndex((line) => line.includes("-->"));
    if (timeLineIndex < 0) continue;

    const [startRaw, endRaw] = lines[timeLineIndex].split("-->").map((part) => part.trim().split(/\s+/)[0]);
    const text = lines.slice(timeLineIndex + 1).join(" ");
    const displayText = normalizeSubtitleText(text);
    if (!displayText) continue;

    const id = segments.length + 1;
    segments.push({
      segmentId: id,
      startSec: parseVttTime(startRaw),
      endSec: parseVttTime(endRaw),
      sourceTextRaw: text,
      sourceTextDisplay: displayText,
      koText: "",
      sourceCueIds: [id],
      mode: "raw_cue"
    });
  }

  return segments;
}

function parseTtmlSegments(ttmlText) {
  const matches = [...ttmlText.matchAll(/<p\b([^>]*)>([\s\S]*?)<\/p>/gi)];
  return matches
    .map((match, index) => {
      const attributes = match[1] || "";
      const startSec = parseTtmlTime(readXmlAttribute(attributes, "begin"));
      const endRaw = readXmlAttribute(attributes, "end");
      const durRaw = readXmlAttribute(attributes, "dur");
      const endSec = endRaw ? parseTtmlTime(endRaw) : startSec + Math.max(parseTtmlTime(durRaw), 0.001);
      const rawText = match[2].replace(/<br\s*\/?>/gi, " ");
      const displayText = normalizeSubtitleText(rawText);
      if (!displayText) return null;
      const id = index + 1;
      return {
        segmentId: id,
        startSec,
        endSec,
        sourceTextRaw: rawText,
        sourceTextDisplay: displayText,
        koText: "",
        sourceCueIds: [id],
        mode: "raw_cue"
      };
    })
    .filter(Boolean);
}

function parseTtmlTime(value) {
  if (!value) return 0;
  if (value.endsWith("s")) return Number(value.slice(0, -1)) || 0;
  return parseVttTime(value);
}

function parseVttTime(value) {
  const parts = value.split(":");
  const secondsPart = parts.pop() || "0";
  const seconds = Number(secondsPart);
  const minutes = Number(parts.pop() || 0);
  const hours = Number(parts.pop() || 0);
  return hours * 3600 + minutes * 60 + seconds;
}

async function fetchWatchHtml(videoId) {
  const url = `https://www.youtube.com/watch?v=${encodeURIComponent(videoId)}&hl=en`;
  const response = await fetch(url, {
    credentials: "include"
  });
  if (!response.ok) {
    throw new Error(`YouTube 페이지 조회 실패: HTTP ${response.status}`);
  }
  return response.text();
}

function extractCaptionTracks(playerResponse) {
  const tracks =
    playerResponse?.captions?.playerCaptionsTracklistRenderer?.captionTracks || [];

  return tracks
    .filter((track) => track.baseUrl && !track.name?.simpleText?.toLowerCase().includes("chat"))
    .map((track, index) => {
      const languageCode = track.languageCode || "unknown";
      const isGenerated = track.kind === "asr";
      return {
        id: `${languageCode}:${isGenerated ? "auto" : "manual"}:${index}`,
        baseUrl: track.baseUrl,
        languageCode,
        languageLabel: track.name?.simpleText || languageCode,
        isGenerated,
        isTranslatable: Boolean(track.isTranslatable)
      };
    })
    .sort((a, b) => Number(a.isGenerated) - Number(b.isGenerated) || a.languageLabel.localeCompare(b.languageLabel));
}

function addTimedTextFallbackTracks(videoId, tracks) {
  const fallbackTracks = tracks.map((track) => {
    const url = new URL("https://www.youtube.com/api/timedtext");
    url.searchParams.set("v", videoId);
    url.searchParams.set("lang", track.languageCode);
    if (track.isGenerated) {
      url.searchParams.set("kind", "asr");
    }
    return {
      ...track,
      id: `${track.id}:fallback`,
      baseUrl: url.toString(),
      languageLabel: `${track.languageLabel} fallback`
    };
  });

  if (!tracks.some((track) => track.languageCode === "en")) {
    const url = new URL("https://www.youtube.com/api/timedtext");
    url.searchParams.set("v", videoId);
    url.searchParams.set("lang", "en");
    url.searchParams.set("kind", "asr");
    fallbackTracks.push({
      id: "en:auto:fallback-only",
      baseUrl: url.toString(),
      languageCode: "en",
      languageLabel: "English fallback",
      isGenerated: true,
      isTranslatable: false
    });
  }

  return [...tracks, ...fallbackTracks];
}

function extractPlayerResponse(html) {
  const marker = "ytInitialPlayerResponse";
  const index = html.indexOf(marker);
  if (index < 0) {
    throw new Error("YouTube 페이지에서 자막 정보를 찾지 못했습니다.");
  }

  const equalsIndex = html.indexOf("=", index);
  const braceStart = html.indexOf("{", equalsIndex);
  if (braceStart < 0) {
    throw new Error("YouTube player response 파싱에 실패했습니다.");
  }

  const jsonText = readBalancedJson(html, braceStart);
  try {
    return JSON.parse(jsonText);
  } catch (error) {
    throw new Error(`YouTube player response JSON 파싱 실패: ${error.message}`);
  }
}

function readBalancedJson(text, startIndex) {
  let depth = 0;
  let inString = false;
  let escape = false;

  for (let index = startIndex; index < text.length; index += 1) {
    const char = text[index];

    if (inString) {
      if (escape) {
        escape = false;
      } else if (char === "\\") {
        escape = true;
      } else if (char === '"') {
        inString = false;
      }
      continue;
    }

    if (char === '"') {
      inString = true;
    } else if (char === "{") {
      depth += 1;
    } else if (char === "}") {
      depth -= 1;
      if (depth === 0) {
        return text.slice(startIndex, index + 1);
      }
    }
  }

  throw new Error("YouTube player response JSON 범위를 찾지 못했습니다.");
}
