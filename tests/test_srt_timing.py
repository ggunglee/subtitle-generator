from pathlib import Path

from yt_subtitle_aligner.core.models import ExportRequest, Segment
from yt_subtitle_aligner.exporters.factory import create_exporter


def test_srt_export_prevents_overlapping_timestamps() -> None:
    exporter = create_exporter("srt")
    request = ExportRequest(
        segments=[
            Segment(
                segment_id=1,
                start_sec=1.0,
                end_sec=3.0,
                source_text_raw="first",
                source_text_display="First.",
            ),
            Segment(
                segment_id=2,
                start_sec=2.5,
                end_sec=4.0,
                source_text_raw="second",
                source_text_display="Second.",
            ),
        ],
        output_mode="raw_cue",
        translation_mode="source_only",
        export_format="srt",
        output_path=Path("dummy.srt"),
    )

    output = exporter.render(request)

    assert "00:00:01,000 --> 00:00:02,499" in output
    assert "00:00:02,500 --> 00:00:04,000" in output
