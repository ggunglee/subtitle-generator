from yt_subtitle_aligner.core.models import Segment
from yt_subtitle_aligner.services.processing import apply_reference_text_to_segments


def test_reference_text_corrects_misheard_source_words() -> None:
    segments = [
        Segment(
            segment_id=1,
            start_sec=0.0,
            end_sec=1.0,
            source_text_raw="The navel secretary resigned",
            source_text_display="The navel secretary resigned",
        ),
        Segment(
            segment_id=2,
            start_sec=1.0,
            end_sec=2.0,
            source_text_raw="after the hearing.",
            source_text_display="after the hearing.",
        ),
    ]

    corrected = apply_reference_text_to_segments(
        segments,
        "The naval secretary resigned after the hearing.",
    )

    assert corrected[0].source_text_display == "The naval secretary resigned"
    assert corrected[1].source_text_display == "after the hearing."


def test_reference_text_leaves_segments_when_alignment_is_too_weak() -> None:
    segments = [
        Segment(
            segment_id=1,
            start_sec=0.0,
            end_sec=1.0,
            source_text_raw="Completely different words",
            source_text_display="Completely different words",
        )
    ]

    corrected = apply_reference_text_to_segments(segments, "No usable overlap here.")

    assert corrected[0].source_text_display == "Completely different words"
