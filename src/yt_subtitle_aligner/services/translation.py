from __future__ import annotations

import re
from collections.abc import Callable

from deep_translator import GoogleTranslator

from yt_subtitle_aligner.config.settings import GroupingSettings
from yt_subtitle_aligner.core.errors import OperationCancelledError, TranslationError
from yt_subtitle_aligner.core.models import Segment
from yt_subtitle_aligner.core.text import normalize_subtitle_text
from yt_subtitle_aligner.services.processing import group_segments_into_sentences


_WORD_RE = re.compile(r"[A-Za-z0-9']+")
_SPEAKER_PREFIX_RE = re.compile(r"^(>>\s*)+")
_ENDING_EOMI_RE = re.compile(r"(니다|습니까|인가요|이에요|예요|했어요|했죠|입니다|였습니다|됩니다|됐다|했다|한다|된다|예요|에요)[.!?…]?$")
_LEADING_PARTICLE_RE = re.compile(r"^(그리고|그러나|하지만|또는|또|특히|지금|그런데|그래서)\b")


class SegmentTranslator:
    def __init__(self, batch_size: int = 40) -> None:
        self.batch_size = batch_size

    def translate_segments(
        self,
        segments: list[Segment],
        provider: str = "google",
        target_language: str = "ko",
        source_language_code: str | None = None,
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
                    translated.append(self._with_ko_text(segment, normalize_subtitle_text(ko_text)))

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
    if len(parts) < 2:
        return parts

    for index in range(len(parts) - 1):
        current = parts[index].strip()
        nxt = parts[index + 1].strip()
        if not current or not nxt:
            continue
        nxt_tokens = nxt.split()
        if len(nxt_tokens) <= 1:
            continue
        if _ENDING_EOMI_RE.search(current):
            if _LEADING_PARTICLE_RE.match(nxt_tokens[0]):
                continue
            moved = nxt_tokens.pop(0)
            parts[index] = f"{current} {moved}".strip()
            parts[index + 1] = " ".join(nxt_tokens).strip() or "..."

    return parts


def _rebalance_leading_connectors(parts: list[str]) -> list[str]:
    return parts


def _translation_grouping_settings(base: GroupingSettings) -> GroupingSettings:
    return GroupingSettings(
        max_gap_sec=max(base.max_gap_sec, 2.5),
        max_duration_sec=max(base.max_duration_sec, 24.0),
        max_chars=max(base.max_chars, 240),
        prefer_sentence_final_punctuation=base.prefer_sentence_final_punctuation,
        dedupe_identical_consecutive_cues=base.dedupe_identical_consecutive_cues,
    )
