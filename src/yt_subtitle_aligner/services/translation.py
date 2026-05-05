from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from collections.abc import Callable
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from deep_translator import GoogleTranslator

from yt_subtitle_aligner.config.settings import GroupingSettings
from yt_subtitle_aligner.core.errors import OperationCancelledError, TranslationError
from yt_subtitle_aligner.core.models import Segment
from yt_subtitle_aligner.core.paths import get_user_data_dir
from yt_subtitle_aligner.core.text import normalize_subtitle_text
from yt_subtitle_aligner.services.processing import group_segments_into_sentences


_WORD_RE = re.compile(r"[A-Za-z0-9']+")
_SPEAKER_PREFIX_RE = re.compile(r"^(>>\s*)+")
_ENDING_EOMI_RE = re.compile(r"(니다|습니까|인가요|이에요|예요|했어요|했죠|입니다|였습니다|됩니다|됐다|했다|한다|된다|예요|에요)[.!?…]?$")
_LEADING_PARTICLE_RE = re.compile(r"^(그리고|그러나|하지만|또는|또|특히|지금|그런데|그래서)\b")
_TRAILING_ORPHAN_RE = re.compile(
    r"(?P<head>.*?)(?P<orphan>(?:이|가|을|를|은|는|의|도|저는|제가|그는|그녀는|우리는|여러분은|맛의))$"
)
_JSON_ARRAY_RE = re.compile(r"\[[\s\S]*\]")
_GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
_GEMINI_USAGE_FILE = "gemini-usage.json"


@dataclass(frozen=True, slots=True)
class GeminiUsageSummary:
    day: str
    used_chars: int
    daily_budget: int

    @property
    def remaining_chars(self) -> int:
        return max(0, self.daily_budget - self.used_chars)

    @property
    def percent_used(self) -> int:
        if self.daily_budget <= 0:
            return 0
        return min(100, int(self.used_chars / self.daily_budget * 100))


class SegmentTranslator:
    def __init__(self, batch_size: int = 40) -> None:
        self.batch_size = batch_size

    def translate_segments(
        self,
        segments: list[Segment],
        provider: str = "google",
        target_language: str = "ko",
        source_language_code: str | None = None,
        api_key: str = "",
        gemini_model: str = "gemini-2.5-flash-lite",
        gemini_daily_char_budget: int = 200_000,
        gemini_batch_char_limit: int = 12_000,
        progress_callback: Callable[[int, str], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> list[Segment]:
        if not segments:
            return []

        if target_language == "ko" and source_language_code and source_language_code.startswith("ko"):
            if progress_callback:
                progress_callback(100, "이미 한국어 자막이라 번역을 건너뜁니다.")
            return [self._with_ko_text(segment, segment.source_text_display) for segment in segments]

        if provider == "mock":
            translated: list[Segment] = []
            total = len(segments)
            for index, segment in enumerate(segments, start=1):
                self._ensure_not_cancelled(should_cancel)
                translated.append(self._with_ko_text(segment, f"[MOCK KO] {segment.source_text_display}"))
                if progress_callback:
                    progress_callback(int(index / total * 100), f"번역 중... {index}/{total}")
            return translated

        if provider == "gemini":
            return self._translate_segments_with_gemini(
                segments,
                target_language=target_language,
                api_key=api_key,
                model=gemini_model,
                daily_char_budget=gemini_daily_char_budget,
                batch_char_limit=gemini_batch_char_limit,
                progress_callback=progress_callback,
                should_cancel=should_cancel,
            )

        if provider != "google":
            raise TranslationError(f"지원하지 않는 번역 provider입니다: {provider}")

        try:
            translator = GoogleTranslator(source="auto", target=target_language)
            translated: list[Segment] = []
            total = len(segments)

            for batch_start in range(0, total, self.batch_size):
                self._ensure_not_cancelled(should_cancel)
                batch_end = min(batch_start + self.batch_size, total)
                batch_segments = segments[batch_start:batch_end]
                batch_texts = [segment.source_text_display for segment in batch_segments]
                batch_results = translator.translate_batch(batch_texts)

                if len(batch_results) != len(batch_segments):
                    raise TranslationError("번역 batch 결과 수가 세그먼트 수와 일치하지 않습니다.")

                for segment, ko_text in zip(batch_segments, batch_results):
                    ko_text = normalize_subtitle_text(ko_text)
                    translated.append(self._with_ko_text(segment, ko_text))

                if progress_callback:
                    progress_callback(int(batch_end / total * 100), f"번역 중... {batch_end}/{total}")

            return translated
        except Exception as exc:
            if isinstance(exc, OperationCancelledError):
                raise
            raise TranslationError(f"번역 실패: {exc}") from exc

    def translate_with_context(
        self,
        segments: list[Segment],
        grouping_settings: GroupingSettings,
        provider: str = "google",
        target_language: str = "ko",
        source_language_code: str | None = None,
        api_key: str = "",
        gemini_model: str = "gemini-2.5-flash-lite",
        gemini_daily_char_budget: int = 200_000,
        gemini_batch_char_limit: int = 12_000,
        progress_callback: Callable[[int, str], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> list[Segment]:
        if not segments:
            return []

        grouped = group_segments_into_sentences(segments, _translation_grouping_settings(grouping_settings))
        grouped_translated = self.translate_segments(
            grouped,
            provider=provider,
            target_language=target_language,
            source_language_code=source_language_code,
            api_key=api_key,
            gemini_model=gemini_model,
            gemini_daily_char_budget=gemini_daily_char_budget,
            gemini_batch_char_limit=gemini_batch_char_limit,
            progress_callback=progress_callback,
            should_cancel=should_cancel,
        )

        translated_by_id: dict[int, Segment] = {}
        segment_by_id = {segment.segment_id: segment for segment in segments}

        for grouped_segment in grouped_translated:
            member_segments = [
                segment_by_id[cue_id]
                for cue_id in grouped_segment.source_cue_ids
                if cue_id in segment_by_id
            ]
            if not member_segments:
                continue

            parts = split_translated_text_by_segments(
                grouped_segment.ko_text or "",
                member_segments,
            )
            for segment, ko_text in zip(member_segments, parts):
                translated_by_id[segment.segment_id] = self._with_ko_text(segment, ko_text)

        return [
            translated_by_id.get(segment.segment_id, self._with_ko_text(segment, None))
            for segment in segments
        ]

    @staticmethod
    def _with_ko_text(segment: Segment, ko_text: str | None) -> Segment:
        return Segment(
            segment_id=segment.segment_id,
            start_sec=segment.start_sec,
            end_sec=segment.end_sec,
            source_text_raw=segment.source_text_raw,
            source_text_display=segment.source_text_display,
            ko_text=ko_text,
            source_cue_ids=list(segment.source_cue_ids),
            mode=segment.mode,
        )

    @staticmethod
    def _ensure_not_cancelled(should_cancel: Callable[[], bool] | None) -> None:
        if should_cancel and should_cancel():
            raise OperationCancelledError("작업이 사용자에 의해 중단되었습니다.")

    def _translate_segments_with_gemini(
        self,
        segments: list[Segment],
        target_language: str,
        api_key: str,
        model: str,
        daily_char_budget: int,
        batch_char_limit: int,
        progress_callback: Callable[[int, str], None] | None,
        should_cancel: Callable[[], bool] | None,
    ) -> list[Segment]:
        if not api_key.strip():
            raise TranslationError(
                "Gemini API 키가 필요합니다. '무료 Gemini API 키 받기' 버튼으로 Google AI Studio에서 키를 만든 뒤 입력해주세요."
            )

        translated: list[Segment] = []
        total = len(segments)
        translated_count = 0
        batches = _chunk_segments_for_gemini(
            segments,
            max_items=min(self.batch_size, 20),
            max_chars=batch_char_limit,
        )
        for batch_segments in batches:
            self._ensure_not_cancelled(should_cancel)
            estimated_input_chars = estimate_gemini_request_chars(
                [segment.source_text_display for segment in batch_segments]
            )
            usage = get_gemini_usage_summary(daily_char_budget)
            if estimated_input_chars > usage.remaining_chars:
                raise TranslationError(
                    "오늘 설정된 Gemini 무료 사용 안전 예산을 넘을 수 있습니다. "
                    f"남은 추정 분량: {usage.remaining_chars:,}자, 이번 묶음: {estimated_input_chars:,}자. "
                    "시간 범위를 줄이거나 내일 다시 시도하거나 config의 gemini_daily_char_budget을 조정해주세요."
                )

            batch_results = translate_texts_with_gemini(
                [segment.source_text_display for segment in batch_segments],
                target_language=target_language,
                api_key=api_key,
                model=model,
            )
            record_gemini_usage(estimated_input_chars + sum(len(item) for item in batch_results))

            if len(batch_results) != len(batch_segments):
                raise TranslationError("Gemini 번역 결과 수가 세그먼트 수와 일치하지 않습니다.")

            for segment, ko_text in zip(batch_segments, batch_results):
                translated.append(self._with_ko_text(segment, normalize_subtitle_text(ko_text)))

            translated_count += len(batch_segments)
            if progress_callback:
                current_usage = get_gemini_usage_summary(daily_char_budget)
                progress_callback(
                    int(translated_count / total * 100),
                    f"Gemini 고품질 번역 중... {translated_count}/{total} "
                    f"(오늘 남은 추정 {current_usage.remaining_chars:,}자)",
                )

        return translated


def translate_texts_with_gemini(
    texts: list[str],
    target_language: str,
    api_key: str,
    model: str = "gemini-2.5-flash-lite",
) -> list[str]:
    if not texts:
        return []

    items = [{"id": index + 1, "text": text} for index, text in enumerate(texts)]
    prompt = (
        "You are a professional subtitle translator. Translate the following subtitle segments into natural Korean.\n"
        "Use the surrounding segments as context, especially for ambiguous words and phrases.\n"
        "This is often comedy, political satire, or live press dialogue. Preserve jokes, irony, and deliberate wording.\n"
        "Do not omit addresses or audience labels such as 'members of the press'; translate them naturally.\n"
        "Text inside quotation marks is usually a title, quote, or exact wording. Preserve the title/quote meaning and do not invent a different title.\n"
        "For known titles, use the established Korean title when certain; otherwise keep the quoted English title with a brief Korean rendering only if helpful.\n"
        "Translate beverage and food terms accurately: vermouth is 베르무트.\n"
        "Examples of ambiguity handling: in personnel, military, government, or corporate news, translate 'departure' "
        "as resignation/departure from office rather than travel departure; translate 'fired' as dismissed/removed "
        "when it means losing a job or post.\n"
        "For mock-heroic phrases like 'the man, the myth, the liability', keep the comic contrast; do not flatten it into a literal financial/legal liability unless context requires it.\n"
        "Keep names and factual details intact. Do not add explanations. Preserve the number and order of items.\n"
        "Return only a JSON array in this exact shape: [{\"id\":1,\"ko\":\"...\"}].\n"
        f"Target language code: {target_language}\n"
        f"Items: {json.dumps(items, ensure_ascii=False)}"
    )

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": prompt}],
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }
    response_text = _post_gemini_generate_content(payload, api_key=api_key, model=model)
    raw_text = _extract_gemini_text(response_text)
    records = _parse_gemini_translation_records(raw_text)
    by_id = {int(item.get("id")): str(item.get("ko") or "").strip() for item in records if item.get("id") is not None}
    return [by_id.get(index + 1, "") for index in range(len(texts))]


def estimate_gemini_request_chars(texts: list[str]) -> int:
    return sum(len(text) for text in texts) + 1800


def estimate_gemini_translation_chars(
    segments: list[Segment],
    grouping_settings: GroupingSettings | None = None,
    batch_char_limit: int = 12_000,
    batch_size: int = 20,
) -> int:
    if grouping_settings is not None:
        segments = group_segments_into_sentences(segments, _translation_grouping_settings(grouping_settings))

    batches = _chunk_segments_for_gemini(
        segments,
        max_items=min(batch_size, 20),
        max_chars=batch_char_limit,
    )
    return sum(
        estimate_gemini_request_chars([segment.source_text_display for segment in batch])
        for batch in batches
    )


def get_gemini_usage_summary(daily_budget: int = 200_000) -> GeminiUsageSummary:
    today = date.today().isoformat()
    payload = _read_gemini_usage()
    if payload.get("day") != today:
        return GeminiUsageSummary(day=today, used_chars=0, daily_budget=max(0, daily_budget))
    return GeminiUsageSummary(
        day=today,
        used_chars=max(0, int(payload.get("used_chars") or 0)),
        daily_budget=max(0, daily_budget),
    )


def record_gemini_usage(chars: int) -> GeminiUsageSummary:
    today = date.today().isoformat()
    payload = _read_gemini_usage()
    used_chars = int(payload.get("used_chars") or 0) if payload.get("day") == today else 0
    payload = {
        "day": today,
        "used_chars": max(0, used_chars + max(0, chars)),
    }
    _usage_path().write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return GeminiUsageSummary(day=today, used_chars=payload["used_chars"], daily_budget=0)


def _read_gemini_usage() -> dict:
    path = _usage_path()
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _usage_path() -> Path:
    return get_user_data_dir() / _GEMINI_USAGE_FILE


def _chunk_segments_for_gemini(
    segments: list[Segment],
    max_items: int,
    max_chars: int,
) -> list[list[Segment]]:
    chunks: list[list[Segment]] = []
    current: list[Segment] = []
    current_chars = 0
    item_limit = max(1, max_items)
    char_limit = max(1000, max_chars)

    for segment in segments:
        segment_chars = max(1, len(segment.source_text_display))
        should_flush = (
            bool(current)
            and (len(current) >= item_limit or current_chars + segment_chars > char_limit)
        )
        if should_flush:
            chunks.append(current)
            current = []
            current_chars = 0

        current.append(segment)
        current_chars += segment_chars

    if current:
        chunks.append(current)
    return chunks


def _post_gemini_generate_content(payload: dict, api_key: str, model: str) -> str:
    query = urlencode({"key": api_key.strip()})
    url = f"{_GEMINI_API_URL.format(model=model)}?{query}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=60) as response:
            return response.read().decode("utf-8")
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise TranslationError(f"Gemini API 오류 HTTP {exc.code}: {detail[:500]}") from exc
    except (OSError, URLError) as exc:
        raise TranslationError(f"Gemini API 연결 실패: {exc}") from exc


def _extract_gemini_text(response_text: str) -> str:
    try:
        payload = json.loads(response_text)
    except json.JSONDecodeError as exc:
        raise TranslationError("Gemini 응답을 JSON으로 파싱하지 못했습니다.") from exc

    candidates = payload.get("candidates") or []
    parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
    text = "".join(str(part.get("text") or "") for part in parts).strip()
    if not text:
        raise TranslationError("Gemini가 빈 번역 결과를 반환했습니다.")
    return text


def _parse_gemini_translation_records(text: str) -> list[dict]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        match = _JSON_ARRAY_RE.search(text)
        if not match:
            raise TranslationError("Gemini 번역 결과에서 JSON 배열을 찾지 못했습니다.")
        try:
            payload = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise TranslationError("Gemini 번역 결과 JSON 파싱에 실패했습니다.") from exc

    if not isinstance(payload, list):
        raise TranslationError("Gemini 번역 결과가 JSON 배열이 아닙니다.")
    return [item for item in payload if isinstance(item, dict)]


def split_translated_text_by_segments(text: str, segments: list[Segment]) -> list[str]:
    clean_text = normalize_subtitle_text(text)
    if not segments:
        return []
    if len(segments) == 1:
        return [clean_text]

    speaker_prefix = ""
    prefix_match = _SPEAKER_PREFIX_RE.match(clean_text)
    if prefix_match:
        speaker_prefix = prefix_match.group(0)
        clean_text = clean_text[prefix_match.end():].strip()

    tokens = clean_text.split()
    if not tokens:
        return [speaker_prefix.strip()] + [""] * (len(segments) - 1) if speaker_prefix else [""] * len(segments)

    source_weights = [_source_weight(segment.source_text_display) for segment in segments]
    boundaries = _choose_token_boundaries(tokens, source_weights)
    parts: list[str] = []
    start = 0
    for boundary in boundaries:
        parts.append(" ".join(tokens[start:boundary]).strip())
        start = boundary
    parts.append(" ".join(tokens[start:]).strip())

    if speaker_prefix:
        parts[0] = f"{speaker_prefix}{parts[0]}".strip()

    parts = _rebalance_empty_parts(parts)
    parts = _rebalance_for_sentence_endings(parts)
    parts = _rebalance_trailing_orphans(parts)
    parts = _rebalance_leading_connectors(parts)
    return parts


def _source_weight(text: str) -> int:
    words = _WORD_RE.findall(text)
    if words:
        return max(1, len(words))
    return max(1, len(text.strip()))


def _allocate_counts(total_items: int, weights: list[int]) -> list[int]:
    if not weights:
        return []

    if total_items <= len(weights):
        counts = [1 if index < total_items else 0 for index in range(len(weights))]
        return counts

    total_weight = sum(weights)
    raw = [total_items * weight / total_weight for weight in weights]
    counts = [max(1, int(value)) for value in raw]

    while sum(counts) > total_items:
        index = max(range(len(counts)), key=lambda i: counts[i] - raw[i])
        if counts[index] > 1:
            counts[index] -= 1
        else:
            break

    while sum(counts) < total_items:
        index = max(range(len(counts)), key=lambda i: raw[i] - counts[i])
        counts[index] += 1

    return counts


def _choose_token_boundaries(tokens: list[str], weights: list[int]) -> list[int]:
    total_items = len(tokens)
    if len(weights) <= 1:
        return []

    counts = _allocate_counts(total_items, weights)
    raw_targets: list[int] = []
    cumulative = 0
    for count in counts[:-1]:
        cumulative += count
        raw_targets.append(cumulative)

    boundaries: list[int] = []
    min_boundary = 1
    max_boundary = total_items - (len(weights) - 1)

    for index, target in enumerate(raw_targets):
        lower_bound = max(min_boundary, index + 1)
        upper_bound = min(total_items - (len(raw_targets) - index), max_boundary)
        boundary = _find_best_boundary(tokens, target, lower_bound, upper_bound)
        boundaries.append(boundary)
        min_boundary = boundary + 1

    return boundaries


def _find_best_boundary(tokens: list[str], target: int, lower_bound: int, upper_bound: int) -> int:
    best_boundary = target
    best_score = 10**9

    for boundary in range(lower_bound, upper_bound + 1):
        previous_token = tokens[boundary - 1]
        next_token = tokens[boundary] if boundary < len(tokens) else ""
        distance = abs(boundary - target)
        score = distance * 10 + _boundary_penalty(previous_token, next_token)
        if score < best_score:
            best_score = score
            best_boundary = boundary

    return best_boundary


def _boundary_penalty(previous_token: str, next_token: str) -> int:
    penalty = 20

    if previous_token.endswith((".", "!", "?", "…")):
        penalty -= 35
    elif previous_token.endswith((",", ":")):
        penalty -= 16
    elif previous_token.endswith(("요", "다", "죠", "네", "까")):
        penalty -= 10

    if _LEADING_PARTICLE_RE.match(next_token):
        penalty -= 6

    if next_token in {"을", "를", "이", "가", "은", "는", "에", "의", "와", "과"}:
        penalty += 10

    return penalty


def _rebalance_empty_parts(parts: list[str]) -> list[str]:
    if not parts:
        return parts

    for index, part in enumerate(parts):
        if part:
            continue
        if index > 0 and parts[index - 1]:
            tokens = parts[index - 1].split()
            if len(tokens) > 1:
                moved = tokens.pop()
                parts[index - 1] = " ".join(tokens).strip()
                parts[index] = moved

    for index, part in enumerate(parts):
        if not part:
            parts[index] = "..."

    return parts


def _rebalance_for_sentence_endings(parts: list[str]) -> list[str]:
    return parts


def _rebalance_trailing_orphans(parts: list[str]) -> list[str]:
    if len(parts) < 2:
        return parts

    for index in range(len(parts) - 1):
        current = parts[index].strip()
        nxt = parts[index + 1].strip()
        if not current or not nxt:
            continue

        tokens = current.split()
        if len(tokens) < 2:
            continue

        last = tokens[-1]
        previous_text = " ".join(tokens[:-1])
        should_move = last in {"이", "가", "을", "를", "은", "는", "의", "저는", "제가", "그는", "그녀는", "우리는", "여러분은"}
        should_move = should_move or (
            last.endswith("의") and bool(re.search(r"[.!?…]\s*$", previous_text))
        )
        should_move = should_move or (
            last.endswith(("은", "는")) and bool(re.search(r"[.!?…]\s*$", previous_text))
        )
        if should_move:
            parts[index] = previous_text.strip()
            parts[index + 1] = f"{last} {nxt}".strip()

    return parts


def _rebalance_leading_connectors(parts: list[str]) -> list[str]:
    return parts


def _translation_grouping_settings(base: GroupingSettings) -> GroupingSettings:
    return GroupingSettings(
        max_gap_sec=max(base.max_gap_sec, 4.0),
        max_duration_sec=max(base.max_duration_sec, 45.0),
        max_chars=max(base.max_chars, 700),
        prefer_sentence_final_punctuation=base.prefer_sentence_final_punctuation,
        dedupe_identical_consecutive_cues=base.dedupe_identical_consecutive_cues,
    )
