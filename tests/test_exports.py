from pathlib import Path

from yt_subtitle_aligner.core.models import ExportRequest, Segment
from yt_subtitle_aligner.exporters.factory import create_exporter


def _segments() -> list[Segment]:
    return [
        Segment(
            segment_id=31,
            start_sec=10.0,
            end_sec=12.0,
            source_text_raw="we need stable alignment",
            source_text_display="We need stable alignment.",
            ko_text="안정적인 정렬이 필요합니다.",
            source_cue_ids=[31],
            mode="raw_cue",
        ),
        Segment(
            segment_id=32,
            start_sec=12.1,
            end_sec=14.5,
            source_text_raw="translation quality comes second",
            source_text_display="Translation quality comes second.",
            ko_text="번역 품질은 그다음입니다.",
            source_cue_ids=[32, 33],
            mode="sentence_grouped",
        ),
    ]


def test_txt_export_bilingual_raw() -> None:
    exporter = create_exporter("txt")
    request = ExportRequest(
        segments=[_segments()[0]],
        output_mode="raw_cue",
        translation_mode="bilingual_source_ko",
        export_format="txt",
        output_path=Path("dummy.txt"),
    )
    output = exporter.render(request)
    assert "[00:00:10.000 --> 00:00:12.000]" in output
    assert "We need stable alignment." in output
    assert "안정적인 정렬이 필요합니다." in output


def test_srt_export_grouped_includes_cue_refs() -> None:
    exporter = create_exporter("srt")
    request = ExportRequest(
        segments=[_segments()[1]],
        output_mode="sentence_grouped",
        translation_mode="bilingual_source_ko",
        export_format="srt",
        output_path=Path("dummy.srt"),
    )
    output = exporter.render(request)
    assert "1\n00:00:12,100 --> 00:00:14,500" in output
    assert "source cue ids: 32-33" in output
    assert "source: Translation quality comes second." in output
    assert "ko: 번역 품질은 그다음입니다." in output
