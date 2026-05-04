import { DEFAULT_SETTINGS } from "./models.js";
import { buildFilename, renderExport } from "./exporter.js";
import { filterByTimeRange, normalizeSegments, applyOutputMode } from "./processing.js";
import {
  buildSubtitleUrl,
  getVideoInfo,
  fetchSubtitleSegments,
  videoInfoFromPlayerResponse
} from "./subtitleFetcher.js";
import { parseTime } from "./time.js";
import { translateSegments } from "./translator.js";

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  handleMessage(message)
    .then((result) => sendResponse({ ok: true, result }))
    .catch((error) => sendResponse({ ok: false, error: error.message || String(error) }));
  return true;
});

async function handleMessage(message) {
  if (message.type === "GET_VIDEO_INFO") {
    const tab = await getActiveTab();
    return getVideoInfoForTab(tab);
  }

  if (message.type === "RUN_EXPORT") {
    const tab = await getActiveTab();
    return runExport(tab, message.options || {});
  }

  throw new Error("알 수 없는 요청입니다.");
}

async function runExport(tab, options) {
  const settings = {
    ...DEFAULT_SETTINGS,
    ...options
  };

  reportProgress(5, "영상 정보 조회 중...");
  const info = await getVideoInfoForTab(tab);
  if (!info.tracks.length) {
    throw new Error("사용 가능한 자막 트랙이 없습니다.");
  }

  const tracksToTry = orderTracksForFallback(info.tracks, settings.trackId);

  reportProgress(20, "자막 다운로드 중...");
  const { track: selectedTrack, segments: fetchedSegments } = await fetchFirstAvailableSegments(tab.id, tracksToTry);
  let segments = fetchedSegments;
  segments = normalizeSegments(segments);
  segments = filterByTimeRange(segments, parseTime(settings.startTime), parseTime(settings.endTime));
  if (!segments.length) {
    throw new Error("시간 범위 적용 후 남은 자막이 없습니다.");
  }

  reportProgress(35, "자막 정렬 중...");
  segments = applyOutputMode(segments, settings.outputMode, settings);

  if (settings.translationMode !== "source_only") {
    segments = await translateSegments(segments, (percent, message) => {
      reportProgress(40 + Math.round(percent * 0.45), message);
    });
  }

  reportProgress(90, "파일 생성 중...");
  const content = renderExport(segments, settings);
  const filename = buildFilename(info.title, settings.outputMode, settings.translationMode, settings.exportFormat);
  const url = URL.createObjectURL(new Blob([content], { type: "text/plain;charset=utf-8" }));

  await chrome.downloads.download({
    url,
    filename,
    saveAs: true
  });

  setTimeout(() => URL.revokeObjectURL(url), 30000);
  reportProgress(100, "완료");

  return {
    filename,
    title: info.title,
    track: selectedTrack,
    count: segments.length,
    preview: segments.slice(0, 8)
  };
}

async function getVideoInfoForTab(tab) {
  const pagePlayerResponse = await readPlayerResponseFromPage(tab.id);
  if (pagePlayerResponse) {
    const info = videoInfoFromPlayerResponse(tab.url, pagePlayerResponse);
    if (info.tracks.length) {
      return info;
    }
  }
  return getVideoInfo(tab.url);
}

async function readPlayerResponseFromPage(tabId) {
  try {
    const [result] = await chrome.scripting.executeScript({
      target: { tabId },
      world: "MAIN",
      func: () => {
        if (window.ytInitialPlayerResponse) {
          return window.ytInitialPlayerResponse;
        }
        const scripts = [...document.scripts].map((script) => script.textContent || "");
        const marker = "ytInitialPlayerResponse";
        const source = scripts.find((text) => text.includes(marker));
        if (!source) return null;
        const start = source.indexOf("{", source.indexOf(marker));
        if (start < 0) return null;
        let depth = 0;
        let inString = false;
        let escape = false;
        for (let index = start; index < source.length; index += 1) {
          const char = source[index];
          if (inString) {
            if (escape) escape = false;
            else if (char === "\\") escape = true;
            else if (char === '"') inString = false;
            continue;
          }
          if (char === '"') inString = true;
          else if (char === "{") depth += 1;
          else if (char === "}") {
            depth -= 1;
            if (depth === 0) return JSON.parse(source.slice(start, index + 1));
          }
        }
        return null;
      }
    });
    return result?.result || null;
  } catch {
    return null;
  }
}

async function fetchFirstAvailableSegments(tabId, tracks) {
  const errors = [];
  for (const track of tracks) {
    try {
      const segments = await fetchSubtitleSegments(track, (candidateTrack, format) =>
        fetchSubtitleTextFromPage(tabId, candidateTrack, format)
      );
      if (segments.length) {
        return { track, segments };
      }
    } catch (error) {
      errors.push(`${track.languageLabel}: ${error.message || String(error)}`);
    }
  }
  throw new Error(`사용 가능한 자막 데이터를 가져오지 못했습니다. ${errors.join(" / ")}`);
}

async function fetchSubtitleTextFromPage(tabId, track, format) {
  const url = buildSubtitleUrl(track, format);
  const [result] = await chrome.scripting.executeScript({
    target: { tabId },
    world: "MAIN",
    args: [url, format || "default"],
    func: async (subtitleUrl, label) => {
      const fetchResult = await fetchSubtitle(subtitleUrl, label);
      if (fetchResult.ok && fetchResult.text.trim()) {
        return fetchResult;
      }
      const xhrResult = await xhrSubtitle(subtitleUrl, label);
      if (xhrResult.ok && xhrResult.text.trim()) {
        return xhrResult;
      }
      return {
        ...fetchResult,
        error: [fetchResult.error, xhrResult.error].filter(Boolean).join(" / "),
        length: Math.max(fetchResult.length || 0, xhrResult.length || 0)
      };

      async function fetchSubtitle(url, attemptLabel) {
        try {
          const response = await fetch(url, {
            credentials: "include",
            cache: "no-store",
            headers: {
              "accept": "*/*"
            }
          });
          const text = await response.text();
          return {
            ok: response.ok,
            status: response.status,
            length: text.length,
            text,
            label: attemptLabel,
            method: "fetch"
          };
        } catch (error) {
          return {
            ok: false,
            status: 0,
            length: 0,
            text: "",
            label: attemptLabel,
            method: "fetch",
            error: error.message || String(error)
          };
        }
      }

      function xhrSubtitle(url, attemptLabel) {
        return new Promise((resolve) => {
          const xhr = new XMLHttpRequest();
          xhr.open("GET", url, true);
          xhr.withCredentials = true;
          xhr.setRequestHeader("accept", "*/*");
          xhr.onreadystatechange = () => {
            if (xhr.readyState !== XMLHttpRequest.DONE) return;
            resolve({
              ok: xhr.status >= 200 && xhr.status < 300,
              status: xhr.status,
              length: xhr.responseText.length,
              text: xhr.responseText,
              label: attemptLabel,
              method: "xhr"
            });
          };
          xhr.onerror = () => {
            resolve({
              ok: false,
              status: xhr.status || 0,
              length: 0,
              text: "",
              label: attemptLabel,
              method: "xhr",
              error: "XHR 네트워크 오류"
            });
          };
          xhr.send();
        });
      }
    }
  });

  const payload = result?.result;
  if (!payload) {
    throw new Error(`${format || "default"} 페이지 fetch 결과 없음`);
  }
  if (!payload.ok) {
    throw new Error(`${format || "default"} 페이지 fetch 실패 HTTP ${payload.status}${payload.error ? ` ${payload.error}` : ""}`);
  }
  if (!payload.text || !payload.text.trim()) {
    throw new Error(`${format || "default"} 페이지 fetch/xhr 빈 응답`);
  }
  return payload.text;
}

function orderTracksForFallback(tracks, selectedTrackId) {
  const selected = tracks.find((track) => track.id === selectedTrackId);
  const manual = tracks.filter((track) => !track.isGenerated && track.id !== selectedTrackId);
  const generated = tracks.filter((track) => track.isGenerated && track.id !== selectedTrackId);
  return [selected, ...manual, ...generated].filter(Boolean);
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.url) {
    throw new Error("현재 탭 URL을 읽지 못했습니다.");
  }
  return tab;
}

function reportProgress(percent, message) {
  chrome.runtime.sendMessage({
    type: "PROGRESS",
    percent,
    message
  }).catch(() => {});
}
