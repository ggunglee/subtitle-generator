export async function translateSegments(segments, progress) {
  const translated = [];
  for (let index = 0; index < segments.length; index += 1) {
    const segment = segments[index];
    progress?.(Math.round((index / Math.max(segments.length, 1)) * 100), "번역 중...");
    const koText = await translateText(segment.sourceTextDisplay);
    translated.push({
      ...segment,
      koText
    });
  }
  progress?.(100, "번역 완료");
  return translated;
}

async function translateText(text) {
  const url = new URL("https://translate.googleapis.com/translate_a/single");
  url.searchParams.set("client", "gtx");
  url.searchParams.set("sl", "auto");
  url.searchParams.set("tl", "ko");
  url.searchParams.set("dt", "t");
  url.searchParams.set("q", text);

  const response = await fetch(url.toString());
  if (!response.ok) {
    throw new Error(`번역 실패: HTTP ${response.status}`);
  }

  const responseText = await response.text();
  if (!responseText.trim()) {
    throw new Error("번역 서버가 빈 응답을 반환했습니다. 잠시 후 다시 시도해주세요.");
  }

  let payload;
  try {
    payload = JSON.parse(responseText);
  } catch {
    throw new Error("번역 응답을 JSON으로 파싱하지 못했습니다.");
  }

  const lines = Array.isArray(payload?.[0]) ? payload[0] : [];
  return lines.map((item) => item?.[0] || "").join("").trim();
}
