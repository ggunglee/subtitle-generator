from pathlib import Path

from yt_subtitle_aligner.config.settings import AppSettings
from yt_subtitle_aligner.core.models import ProcessRequest, Segment, SubtitleTrack, TimeRange
from yt_subtitle_aligner.services.pipeline import SubtitleProcessingPipeline


class _Fetcher:
    def fetch_segments(self, _url: str, _track_id: str | None):
        return (
            "video-id",
            "Video Title",
            SubtitleTrack("en-auto", "en", "English", True),
            [
                Segment(1, 0.0, 1.0, "hello", "Hello"),
                Segment(2, 1.0, 2.0, "members of the press", "members of the press"),
            ],
        )


class _Translator:
    def __init__(self) -> None:
        self.calls = 0

    def translate_with_context(self, segments, **_kwargs):
        self.calls += 1
        return [
            Segment(
                segment.segment_id,
                segment.start_sec,
                segment.end_sec,
                segment.source_text_raw,
                segment.source_text_display,
                ko_text=f"KO {segment.source_text_display}",
                source_cue_ids=list(segment.source_cue_ids),
                mode=segment.mode,
            )
            for segment in segments
        ]


def _request(output_dir: Path, output_mode: str) -> ProcessRequest:
    return ProcessRequest(
        youtube_url="https://www.youtube.com/watch?v=video-id",
        selected_track_id="en-auto",
        output_mode=output_mode,
        translation_mode="bilingual_source_ko",
        export_format="txt",
        output_dir=output_dir,
        time_range=TimeRange(),
        translation_provider="gemini",
        translation_api_key="test-key",
    )


def test_gemini_translation_cache_survives_output_mode_changes(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local-data"))
    translator = _Translator()
    pipeline = SubtitleProcessingPipeline(
        settings=AppSettings(),
        fetcher=_Fetcher(),
        translator=translator,
    )

    first = pipeline.process(_request(tmp_path, "raw_cue"))
    second = pipeline.process(_request(tmp_path, "sentence_grouped"))

    assert translator.calls == 1
    assert first.output_path.exists()
    assert second.output_path.exists()
