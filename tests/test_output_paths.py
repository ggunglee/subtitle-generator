from pathlib import Path

from yt_subtitle_aligner.services.pipeline import SubtitleProcessingPipeline


def test_output_path_uses_video_title_and_korean_labels(tmp_path: Path) -> None:
    output_path = SubtitleProcessingPipeline._build_output_path(
        tmp_path,
        'My YouTube: Title? / Test',
        "raw_cue",
        "bilingual_source_ko",
        "txt",
    )

    assert output_path.name == "My YouTube Title Test_기본형식_병기.txt"


def test_output_path_keeps_unique_existing_files(tmp_path: Path) -> None:
    first = tmp_path / "영상_합치기_원문.srt"
    first.write_text("already exists", encoding="utf-8")

    output_path = SubtitleProcessingPipeline._build_output_path(
        tmp_path,
        "영상",
        "sentence_grouped",
        "source_only",
        "srt",
    )

    assert output_path.name == "영상_합치기_원문_2.srt"
