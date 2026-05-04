from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import re

from yt_subtitle_aligner.config.settings import AppSettings
from yt_subtitle_aligner.core.errors import OperationCancelledError, ValidationError
from yt_subtitle_aligner.core.models import (
    ExportRequest,
    OUTPUT_MODE_LABELS,
    PreviewItem,
    ProcessRequest,
    ProcessResult,
    Segment,
    TimeRange,
    TrackListResult,
)
from yt_subtitle_aligner.core.timecode import bracket_range
from yt_subtitle_aligner.exporters.factory import create_exporter
from yt_subtitle_aligner.services.fetcher import YouTubeSubtitleFetcher
from yt_subtitle_aligner.services.processing import (
    apply_reference_text_to_segments,
    filter_segments_by_time_range,
    group_segments_into_sentences,
    normalize_segments,
)
from yt_subtitle_aligner.services.translation import SegmentTranslator


OUTPUT_MODE_FILENAME_LABELS: dict[str, str] = {
    "raw_cue": "기본형식",
    "sentence_grouped": "합치기",
    "plain_text": "전체",
}

TRANSLATION_MODE_FILENAME_LABELS: dict[str, str] = {
    "source_only": "원문",
    "korean_only": "한국어",
    "bilingual_source_ko": "병기",
}

INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class SubtitleProcessingPipeline:
    def __init__(
        self,
        settings: AppSettings | None = None,
        fetcher: YouTubeSubtitleFetcher | None = None,
        translator: SegmentTranslator | None = None,
    ) -> None:
        self.settings = settings or AppSettings()
        self.fetcher = fetcher or YouTubeSubtitleFetcher()
        self.translator = translator or SegmentTranslator()

    def list_tracks(self, youtube_url: str) -> TrackListResult:
        return self.fetcher.list_tracks(youtube_url)

    def process(
        self,
        request: ProcessRequest,
        progress_callback: Callable[[int, str], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> ProcessResult:
        if not request.output_dir:
            raise ValidationError("출력 폴더를 선택해주세요.")

        self._report(progress_callback, 5, "자막 트랙을 불러오는 중...")
        video_id, video_title, track, raw_segments = self.fetcher.fetch_segments(
            request.youtube_url,
            request.selected_track_id,
        )
        self._check_cancelled(should_cancel)

        self._report(progress_callback, 15, "자막을 정리하는 중...")
        segments = normalize_segments(
            raw_segments,
            dedupe_identical_consecutive_cues=self.settings.grouping.dedupe_identical_consecutive_cues,
        )
        segments = filter_segments_by_time_range(segments, request.time_range)
        if not segments:
            raise ValidationError("시간 범위 필터 적용 후 남은 세그먼트가 없습니다.")
        self._check_cancelled(should_cancel)

        if request.source_reference_text.strip():
            self._report(progress_callback, 22, "참고 원문으로 자막 오탈자를 보정하는 중...")
            segments = apply_reference_text_to_segments(segments, request.source_reference_text)
            self._check_cancelled(should_cancel)

        mode_label = OUTPUT_MODE_LABELS.get(request.output_mode, request.output_mode)
        self._report(progress_callback, 30, f"{mode_label} 형태로 구성하는 중...")
        if request.output_mode == "sentence_grouped":
            segments = group_segments_into_sentences(segments, self.settings.grouping)
        elif request.output_mode == "plain_text":
            segments = self._clone_mode(segments, "plain_text")
        else:
            segments = self._clone_mode(segments, "raw_cue")
        self._check_cancelled(should_cancel)

        if request.translation_mode != "source_only":
            self._report(progress_callback, 35, "번역 준비 중...")
            if request.output_mode == "sentence_grouped":
                segments = self.translator.translate_segments(
                    segments,
                    provider=request.translation_provider,
                    target_language=request.target_language,
                    source_language_code=track.language_code,
                    progress_callback=lambda percent, message: self._report(
                        progress_callback,
                        35 + int(percent * 0.55),
                        message,
                    ),
                    should_cancel=should_cancel,
                )
            else:
                segments = self.translator.translate_with_context(
                    segments,
                    grouping_settings=self.settings.grouping,
                    provider=request.translation_provider,
                    target_language=request.target_language,
                    source_language_code=track.language_code,
                    progress_callback=lambda percent, message: self._report(
                        progress_callback,
                        35 + int(percent * 0.55),
                        message,
                    ),
                    should_cancel=should_cancel,
                )
        else:
            self._report(progress_callback, 70, "번역 없이 원문만 유지합니다.")
        self._check_cancelled(should_cancel)

        self._report(progress_callback, 93, "파일로 내보내는 중...")
        output_path = self._build_output_path(
            request.output_dir,
            video_title,
            request.output_mode,
            request.translation_mode,
            request.export_format,
        )
        export_request = ExportRequest(
            segments=segments,
            output_mode=request.output_mode,
            translation_mode=request.translation_mode,
            export_format=request.export_format,
            output_path=output_path,
            include_cue_refs=True,
        )
        exporter = create_exporter(request.export_format)
        exporter.export(export_request)
        self._check_cancelled(should_cancel)

        self._report(progress_callback, 100, "작업 완료")
        return ProcessResult(
            video_id=video_id,
            video_title=video_title,
            track=track,
            segments=segments,
            output_path=output_path,
        )

    @staticmethod
    def preview_items(segments: list[Segment], limit: int = 5) -> list[PreviewItem]:
        items: list[PreviewItem] = []
        for segment in segments[:limit]:
            items.append(
                PreviewItem(
                    segment_id=segment.segment_id,
                    time_range=bracket_range(segment.start_tc, segment.end_tc),
                    source_text=segment.source_text_display,
                    ko_text=segment.ko_text,
                )
            )
        return items

    @staticmethod
    def _build_output_path(
        output_dir: Path,
        video_title: str,
        output_mode: str,
        translation_mode: str,
        export_format: str,
    ) -> Path:
        title = SubtitleProcessingPipeline._sanitize_filename_part(video_title, fallback="youtube")
        mode_label = OUTPUT_MODE_FILENAME_LABELS.get(output_mode, output_mode)
        translation_label = TRANSLATION_MODE_FILENAME_LABELS.get(translation_mode, translation_mode)
        filename = f"{title}_{mode_label}_{translation_label}.{export_format}"
        return SubtitleProcessingPipeline._unique_output_path(output_dir / filename)

    @staticmethod
    def _sanitize_filename_part(value: str, fallback: str = "youtube", max_length: int = 120) -> str:
        sanitized = INVALID_FILENAME_CHARS.sub(" ", value)
        sanitized = re.sub(r"\s+", " ", sanitized).strip(" .")
        if not sanitized:
            sanitized = fallback
        return sanitized[:max_length].rstrip(" .") or fallback

    @staticmethod
    def _unique_output_path(path: Path) -> Path:
        if not path.exists():
            return path

        stem = path.stem
        suffix = path.suffix
        for index in range(2, 1000):
            candidate = path.with_name(f"{stem}_{index}{suffix}")
            if not candidate.exists():
                return candidate
        return path.with_name(f"{stem}_new{suffix}")

    @staticmethod
    def _clone_mode(segments: list[Segment], mode: str) -> list[Segment]:
        return [
            Segment(
                segment_id=segment.segment_id,
                start_sec=segment.start_sec,
                end_sec=segment.end_sec,
                source_text_raw=segment.source_text_raw,
                source_text_display=segment.source_text_display,
                ko_text=segment.ko_text,
                source_cue_ids=list(segment.source_cue_ids),
                mode=mode,
            )
            for segment in segments
        ]

    @staticmethod
    def _report(
        progress_callback: Callable[[int, str], None] | None,
        percent: int,
        message: str,
    ) -> None:
        if progress_callback:
            progress_callback(max(0, min(percent, 100)), message)

    @staticmethod
    def _check_cancelled(should_cancel: Callable[[], bool] | None) -> None:
        if should_cancel and should_cancel():
            raise OperationCancelledError("작업이 사용자에 의해 중단되었습니다.")


def build_mock_segments() -> list[Segment]:
    return [
        Segment(
            segment_id=1,
            start_sec=0.0,
            end_sec=2.4,
            source_text_raw="hello everyone",
            source_text_display="Hello everyone.",
            ko_text="안녕하세요 여러분.",
            source_cue_ids=[1],
            mode="raw_cue",
        ),
        Segment(
            segment_id=2,
            start_sec=2.5,
            end_sec=5.0,
            source_text_raw="today we test subtitle alignment",
            source_text_display="Today we test subtitle alignment.",
            ko_text="오늘은 자막 정렬을 테스트합니다.",
            source_cue_ids=[2],
            mode="raw_cue",
        ),
    ]
