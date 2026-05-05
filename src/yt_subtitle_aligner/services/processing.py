from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from yt_subtitle_aligner.config.settings import GroupingSettings
from yt_subtitle_aligner.core.errors import ValidationError
from yt_subtitle_aligner.core.models import Segment, TimeRange
from yt_subtitle_aligner.core.text import is_obvious_duplicate, normalize_subtitle_text


_WORD_RE = re.compile(r"[\w']+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class _WordToken:
    text: str
    start: int
    end: int


_SENTENCE_ENDINGS = (".", "!", "?", "…")
_NON_SPEECH_CUE_RE = re.compile(
    r"^\s*[\[(]\s*(?:"
    r"music|applause|laughter|laughs|laughing|cheers|booing|silence|"
    r"inaudible|crosstalk|crowd|audience|music stops|music playing|"
    r"박수|웃음|음악|환호|야유|침묵"
    r")[^\])]*[\])]\s*$",
    re.IGNORECASE,
)


def filter_segments_by_time_range(segments: list[Segment], time_range: TimeRange) -> list[Segment]:
    if not time_range.is_active():
        return list(segments)

    start_limit = 0.0 if time_range.start_sec is None else time_range.start_sec
    end_limit = float("inf") if time_range.end_sec is None else time_range.end_sec

    if end_limit < start_limit:
        raise ValidationError("종료 시간은 시작 시간보다 빠를 수 없습니다.")

    return [
        segment
        for segment in segments
        if segment.end_sec >= start_limit and segment.start_sec <= end_limit
    ]


def normalize_segments(
    segments: list[Segment],
    dedupe_identical_consecutive_cues: bool = True,
) -> list[Segment]:
    normalized: list[Segment] = []
    previous_text = ""

    for segment in segments:
        display_text = normalize_subtitle_text(segment.source_text_display or segment.source_text_raw)
        if not display_text:
            continue
        if _is_non_speech_cue(display_text):
            continue

        if dedupe_identical_consecutive_cues and is_obvious_duplicate(previous_text, display_text):
            continue

        normalized.append(
            Segment(
                segment_id=segment.segment_id,
                start_sec=segment.start_sec,
                end_sec=segment.end_sec,
                source_text_raw=segment.source_text_raw,
                source_text_display=display_text,
                ko_text=segment.ko_text,
                source_cue_ids=list(segment.source_cue_ids),
                mode=segment.mode,
            )
        )
        previous_text = display_text

    return normalized


def apply_reference_text_to_segments(
    segments: list[Segment],
    reference_text: str,
) -> list[Segment]:
    """Replace cue source text with aligned chunks from a cleaner reference script."""
    reference_text = normalize_subtitle_text(reference_text)
    if not segments or not reference_text:
        return list(segments)

    source_words: list[str] = []
    source_boundaries: list[int] = [0]
    for segment in segments:
        source_words.extend(_word_texts(segment.source_text_display))
        source_boundaries.append(len(source_words))

    reference_tokens = _word_tokens(reference_text)
    reference_words = [_normalize_word(token.text) for token in reference_tokens]
    if not source_words or not reference_words:
        return list(segments)

    matcher = SequenceMatcher(None, source_words, reference_words, autojunk=False)
    matched_pairs: list[tuple[int, int]] = []
    for tag, source_start, source_end, reference_start, _reference_end in matcher.get_opcodes():
        if tag != "equal":
            continue
        for offset, source_index in enumerate(range(source_start, source_end)):
            matched_pairs.append((source_index, reference_start + offset))

    if len(matched_pairs) < max(2, min(len(source_words), 4)):
        return list(segments)

    spans = _reference_spans_for_boundaries(source_boundaries, matched_pairs, len(reference_words))
    corrected: list[Segment] = []
    for segment, (start_word, end_word) in zip(segments, spans):
        replacement = _reference_slice(reference_text, reference_tokens, start_word, end_word)
        corrected.append(
            Segment(
                segment_id=segment.segment_id,
                start_sec=segment.start_sec,
                end_sec=segment.end_sec,
                source_text_raw=segment.source_text_raw,
                source_text_display=replacement or segment.source_text_display,
                ko_text=segment.ko_text,
                source_cue_ids=list(segment.source_cue_ids),
                mode=segment.mode,
            )
        )
    return corrected


def group_segments_into_sentences(
    segments: list[Segment],
    settings: GroupingSettings,
) -> list[Segment]:
    if not segments:
        return []

    grouped: list[Segment] = []
    buffer: list[Segment] = []

    def flush() -> None:
        if not buffer:
            return
        grouped.append(merge_segments(buffer, mode="sentence_grouped"))
        buffer.clear()

    for segment in segments:
        if not buffer:
            buffer.append(segment)
            continue

        prev = buffer[-1]
        candidate = buffer + [segment]
        gap = max(0.0, segment.start_sec - prev.end_sec)
        duration = candidate[-1].end_sec - candidate[0].start_sec
        char_count = len(" ".join(item.source_text_display for item in candidate))
        buffer_text = " ".join(item.source_text_display for item in buffer).strip()
        ends_sentence = buffer_text.endswith(_SENTENCE_ENDINGS)

        should_flush = False
        if gap > settings.max_gap_sec:
            should_flush = True
        elif duration > settings.max_duration_sec:
            should_flush = True
        elif char_count > settings.max_chars:
            should_flush = True
        elif settings.prefer_sentence_final_punctuation and ends_sentence and len(buffer_text) >= 20:
            should_flush = True

        if should_flush:
            flush()
        buffer.append(segment)

    flush()
    return grouped


def merge_segments(segments: list[Segment], mode: str = "sentence_grouped") -> Segment:
    first = segments[0]
    last = segments[-1]
    source_cue_ids: list[int] = []
    for item in segments:
        source_cue_ids.extend(item.source_cue_ids)

    raw_text = "\n".join(item.source_text_raw for item in segments)
    display_text = " ".join(item.source_text_display for item in segments).strip()
    ko_text = " ".join(item.ko_text or "" for item in segments).strip() or None
    return Segment(
        segment_id=first.segment_id,
        start_sec=first.start_sec,
        end_sec=last.end_sec,
        source_text_raw=raw_text,
        source_text_display=display_text,
        ko_text=ko_text,
        source_cue_ids=source_cue_ids,
        mode=mode,
    )


def _is_non_speech_cue(text: str) -> bool:
    compact = normalize_subtitle_text(text)
    return bool(_NON_SPEECH_CUE_RE.match(compact))


def _word_tokens(text: str) -> list[_WordToken]:
    return [
        _WordToken(match.group(0), match.start(), match.end())
        for match in _WORD_RE.finditer(text)
    ]


def _word_texts(text: str) -> list[str]:
    return [
        word
        for word in (_normalize_word(match.group(0)) for match in _WORD_RE.finditer(text))
        if word
    ]


def _normalize_word(text: str) -> str:
    return re.sub(r"_+", "", text.casefold()).strip("'")


def _reference_spans_for_boundaries(
    source_boundaries: list[int],
    matched_pairs: list[tuple[int, int]],
    reference_word_count: int,
) -> list[tuple[int, int]]:
    boundaries = [
        _estimate_reference_boundary(boundary, matched_pairs, reference_word_count)
        for boundary in source_boundaries
    ]

    for index in range(1, len(boundaries)):
        if boundaries[index] < boundaries[index - 1]:
            boundaries[index] = boundaries[index - 1]

    return [
        (max(0, start), min(reference_word_count, max(start, end)))
        for start, end in zip(boundaries, boundaries[1:])
    ]


def _estimate_reference_boundary(
    source_boundary: int,
    matched_pairs: list[tuple[int, int]],
    reference_word_count: int,
) -> int:
    left: tuple[int, int] | None = None
    right: tuple[int, int] | None = None

    for pair in matched_pairs:
        if pair[0] < source_boundary:
            left = pair
            continue
        right = pair
        break

    if left and right:
        source_delta = right[0] - left[0]
        if source_delta <= 0:
            estimate = left[1] + 1
        else:
            ratio = (source_boundary - left[0]) / source_delta
            estimate = round(left[1] + ratio * (right[1] - left[1]))
    elif left:
        estimate = left[1] + (source_boundary - left[0])
    elif right:
        estimate = right[1] - (right[0] - source_boundary)
    else:
        estimate = source_boundary

    return max(0, min(reference_word_count, estimate))


def _reference_slice(
    text: str,
    tokens: list[_WordToken],
    start_word: int,
    end_word: int,
) -> str:
    if start_word >= end_word or start_word >= len(tokens):
        return ""

    start_word = max(0, start_word)
    end_word = min(len(tokens), end_word)
    char_start = tokens[start_word].start
    char_end = tokens[end_word].start if end_word < len(tokens) else len(text)
    return normalize_subtitle_text(text[char_start:char_end])
