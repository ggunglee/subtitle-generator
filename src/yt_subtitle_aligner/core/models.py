from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from yt_subtitle_aligner.core.timecode import format_timestamp

OutputMode = Literal["raw_cue", "sentence_grouped", "plain_text"]
TranslationMode = Literal["source_only", "korean_only", "bilingual_source_ko"]
ExportFormat = Literal["txt", "srt"]


@dataclass(slots=True)
class Segment:
    segment_id: int
    start_sec: float
    end_sec: float
    source_text_raw: str
    source_text_display: str
    ko_text: str | None = None
    source_cue_ids: list[int] = field(default_factory=list)
    mode: str = "raw_cue"
    start_tc: str = ""
    end_tc: str = ""

    def __post_init__(self) -> None:
        if not self.start_tc:
            self.start_tc = format_timestamp(self.start_sec)
        if not self.end_tc:
            self.end_tc = format_timestamp(self.end_sec)
        if not self.source_cue_ids:
            self.source_cue_ids = [self.segment_id]


@dataclass(slots=True)
class ExportRequest:
    segments: list[Segment]
    output_mode: OutputMode
    translation_mode: TranslationMode
    export_format: ExportFormat
    output_path: Path
    include_cue_refs: bool = True


@dataclass(slots=True)
class SubtitleTrack:
    track_id: str
    language_code: str
    language_label: str
    is_generated: bool
    is_translatable: bool = False
    source: str = "youtube"

    @property
    def display_name(self) -> str:
        track_type = "auto" if self.is_generated else "manual"
        return f"{self.language_label} ({self.language_code}, {track_type})"


@dataclass(slots=True)
class PreviewItem:
    segment_id: int
    time_range: str
    source_text: str
    ko_text: str | None


@dataclass(slots=True)
class TimeRange:
    start_sec: float | None = None
    end_sec: float | None = None

    def is_active(self) -> bool:
        return self.start_sec is not None or self.end_sec is not None


@dataclass(slots=True)
class TrackListResult:
    video_id: str
    video_title: str
    source_language: str | None
    tracks: list[SubtitleTrack]


@dataclass(slots=True)
class ProcessRequest:
    youtube_url: str
    selected_track_id: str | None
    output_mode: OutputMode
    translation_mode: TranslationMode
    export_format: ExportFormat
    output_dir: Path
    time_range: TimeRange = field(default_factory=TimeRange)
    translation_provider: str = "google"
    target_language: str = "ko"
    translation_api_key: str = ""
    gemini_daily_char_budget: int = 200_000
    gemini_batch_char_limit: int = 12_000
    source_reference_text: str = ""


@dataclass(slots=True)
class ProcessResult:
    video_id: str
    video_title: str
    track: SubtitleTrack
    segments: list[Segment]
    output_path: Path


@dataclass(slots=True)
class GeminiEstimate:
    video_id: str
    video_title: str
    track: SubtitleTrack
    segment_count: int
    estimated_chars: int
    used_chars: int
    daily_budget: int
    remaining_chars_after: int
    exceeds_budget: bool
    source_preview: str = ""


OUTPUT_MODE_LABELS: dict[str, str] = {
    "raw_cue": "기본 자막 형식",
    "sentence_grouped": "문장끼리 합치기",
    "plain_text": "본문 전체",
}

TRANSLATION_MODE_LABELS: dict[str, str] = {
    "source_only": "원문",
    "korean_only": "한국어",
    "bilingual_source_ko": "원문-한국어 병기",
}
