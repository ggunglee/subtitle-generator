from yt_subtitle_aligner.config.settings import GroupingSettings
from yt_subtitle_aligner.core.models import Segment, TimeRange
from yt_subtitle_aligner.services.processing import (
    filter_segments_by_time_range,
    group_segments_into_sentences,
    normalize_segments,
)


def _segments() -> list[Segment]:
    return [
        Segment(
            segment_id=31,
            start_sec=10.0,
            end_sec=11.0,
            source_text_raw="we need",
            source_text_display="We need",
            source_cue_ids=[31],
            mode="raw_cue",
        ),
        Segment(
            segment_id=32,
            start_sec=11.1,
            end_sec=12.0,
            source_text_raw="stable alignment.",
            source_text_display="stable alignment.",
            source_cue_ids=[32],
            mode="raw_cue",
        ),
        Segment(
            segment_id=33,
            start_sec=15.0,
            end_sec=16.0,
            source_text_raw="another block",
            source_text_display="Another block",
            source_cue_ids=[33],
            mode="raw_cue",
        ),
    ]


def test_group_segments_merges_close_cues() -> None:
    grouped = group_segments_into_sentences(
        _segments(),
        GroupingSettings(max_gap_sec=1.0, max_duration_sec=10.0, max_chars=100),
    )
    assert len(grouped) == 2
    assert grouped[0].source_cue_ids == [31, 32]
    assert grouped[0].source_text_display == "We need stable alignment."


def test_filter_segments_by_time_range_keeps_overlap() -> None:
    filtered = filter_segments_by_time_range(_segments(), TimeRange(start_sec=11.5, end_sec=15.2))
    assert [segment.segment_id for segment in filtered] == [32, 33]


def test_normalize_segments_drops_non_speech_cues() -> None:
    segments = [
        Segment(1, 0.0, 1.0, "[ Music stops ]", "[ Music stops ]"),
        Segment(2, 1.0, 2.0, "hello", "Hello there."),
        Segment(3, 2.0, 3.0, "(applause)", "(applause)"),
    ]

    normalized = normalize_segments(segments)

    assert [segment.source_text_display for segment in normalized] == ["Hello there."]
