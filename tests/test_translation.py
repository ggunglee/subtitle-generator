from yt_subtitle_aligner.core.errors import OperationCancelledError, TranslationError
from yt_subtitle_aligner.core.models import Segment
from yt_subtitle_aligner.services.translation import (
    SegmentTranslator,
    estimate_gemini_request_chars,
    get_gemini_usage_summary,
    record_gemini_usage,
    _translation_grouping_settings,
    split_translated_text_by_segments,
)
from yt_subtitle_aligner.config.settings import GroupingSettings


def _segments() -> list[Segment]:
    return [
        Segment(
            segment_id=1,
            start_sec=0.0,
            end_sec=1.0,
            source_text_raw="hello",
            source_text_display="Hello",
            source_cue_ids=[1],
            mode="raw_cue",
        ),
        Segment(
            segment_id=2,
            start_sec=1.1,
            end_sec=2.0,
            source_text_raw="world",
            source_text_display="World",
            source_cue_ids=[2],
            mode="raw_cue",
        ),
    ]


def test_mock_translation_reports_progress() -> None:
    progress_updates: list[tuple[int, str]] = []
    translator = SegmentTranslator(batch_size=1)

    translated = translator.translate_segments(
        _segments(),
        provider="mock",
        progress_callback=lambda percent, message: progress_updates.append((percent, message)),
    )

    assert len(translated) == 2
    assert translated[0].ko_text == "[MOCK KO] Hello"
    assert progress_updates[-1][0] == 100


def test_translation_can_be_cancelled() -> None:
    translator = SegmentTranslator(batch_size=1)

    try:
        translator.translate_segments(
            _segments(),
            provider="mock",
            should_cancel=lambda: True,
        )
    except OperationCancelledError:
        pass
    else:  # pragma: no cover
        raise AssertionError("expected OperationCancelledError")


def test_gemini_translation_requires_api_key() -> None:
    translator = SegmentTranslator(batch_size=1)

    try:
        translator.translate_segments(
            _segments(),
            provider="gemini",
            api_key="",
        )
    except TranslationError as exc:
        assert "Gemini API 키" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected TranslationError")


def test_gemini_usage_summary_tracks_today(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert get_gemini_usage_summary(100).used_chars == 0
    record_gemini_usage(35)
    summary = get_gemini_usage_summary(100)

    assert summary.used_chars == 35
    assert summary.remaining_chars == 65
    assert summary.percent_used == 35


def test_gemini_request_estimate_includes_prompt_overhead() -> None:
    assert estimate_gemini_request_chars(["abc", "defgh"]) > 8


def test_split_translated_text_by_segments_preserves_flow_better() -> None:
    segments = [
        Segment(
            segment_id=1,
            start_sec=0.0,
            end_sec=1.0,
            source_text_raw="Mr. Leer, I'm sorry. What is your",
            source_text_display="Mr. Leer, I'm sorry. What is your",
            source_cue_ids=[1],
            mode="raw_cue",
        ),
        Segment(
            segment_id=2,
            start_sec=1.0,
            end_sec=2.0,
            source_text_raw="reaction to the departure of the Navy",
            source_text_display="reaction to the departure of the Navy",
            source_cue_ids=[2],
            mode="raw_cue",
        ),
        Segment(
            segment_id=3,
            start_sec=2.0,
            end_sec=3.0,
            source_text_raw="Secretary particularly in the midst of",
            source_text_display="Secretary particularly in the midst of",
            source_cue_ids=[3],
            mode="raw_cue",
        ),
        Segment(
            segment_id=4,
            start_sec=3.0,
            end_sec=4.0,
            source_text_raw="the ongoing Iran?",
            source_text_display="the ongoing Iran?",
            source_cue_ids=[4],
            mode="raw_cue",
        ),
    ]

    parts = split_translated_text_by_segments(
        "리어 씨, 죄송해요. 해군 장관이 지금 이란 전쟁이 진행 중인 상황에서 떠나는 것에 대한 당신의 반응은 무엇입니까?",
        segments,
    )

    assert len(parts) == 4
    assert parts[0].startswith("리어 씨, 죄송해요.")
    assert "이란 전쟁이" in parts[1] or "해군 장관이" in parts[1]
    assert parts[-1].endswith("무엇입니까?")


def test_translation_grouping_settings_are_more_lenient_than_output_grouping() -> None:
    base = GroupingSettings(max_gap_sec=1.2, max_duration_sec=12.0, max_chars=120)
    translation_grouping = _translation_grouping_settings(base)

    assert translation_grouping.max_gap_sec >= 2.5
    assert translation_grouping.max_duration_sec >= 24.0
    assert translation_grouping.max_chars >= 240


def test_split_translated_text_handles_sentence_ending_more_naturally() -> None:
    segments = [
        Segment(
            segment_id=1,
            start_sec=0.0,
            end_sec=1.0,
            source_text_raw="disgrace at this point and the",
            source_text_display="disgrace at this point and the",
            source_cue_ids=[1],
            mode="raw_cue",
        ),
        Segment(
            segment_id=2,
            start_sec=1.0,
            end_sec=2.0,
            source_text_raw="mismanagement at the Department",
            source_text_display="mismanagement at the Department",
            source_cue_ids=[2],
            mode="raw_cue",
        ),
    ]

    parts = split_translated_text_by_segments(
        "완전하고 총체적인 망신거리입니다. 그리고 이례적일 정도로 국방부를 잘못 운영하고 있습니다.",
        segments,
    )

    assert len(parts) == 2
    assert "망신거리입니다." in parts[0]
    assert parts[1].startswith("그리고")
