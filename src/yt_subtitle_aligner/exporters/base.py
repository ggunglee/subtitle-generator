from __future__ import annotations

from abc import ABC, abstractmethod

from yt_subtitle_aligner.core.errors import ExportError
from yt_subtitle_aligner.core.models import ExportRequest, Segment
from yt_subtitle_aligner.core.timecode import bracket_range


class BaseExporter(ABC):
    @abstractmethod
    def render(self, request: ExportRequest) -> str:
        raise NotImplementedError

    def export(self, request: ExportRequest) -> None:
        try:
            request.output_path.parent.mkdir(parents=True, exist_ok=True)
            request.output_path.write_text(self.render(request), encoding="utf-8")
        except OSError as exc:
            raise ExportError(f"failed to export file: {request.output_path}") from exc

    def segment_lines(self, segment: Segment, request: ExportRequest) -> list[str]:
        lines: list[str] = []

        if request.output_mode != "plain_text":
            lines.append(bracket_range(segment.start_tc, segment.end_tc))

        if request.output_mode == "sentence_grouped" and request.include_cue_refs:
            cue_ref_text = self._format_cue_refs(segment.source_cue_ids)
            lines.append(f"source cue ids: {cue_ref_text}")

        source_text = segment.source_text_display.strip()
        ko_text = (segment.ko_text or "").strip()

        if request.translation_mode == "source_only":
            lines.append(source_text)
        elif request.translation_mode == "korean_only":
            if ko_text:
                lines.append(ko_text)
        elif request.translation_mode == "bilingual_source_ko":
            if request.output_mode == "sentence_grouped":
                lines.append(f"source: {source_text}")
                lines.append(f"ko: {ko_text}")
            else:
                lines.append(source_text)
                lines.append(ko_text)

        return [line for line in lines if line != ""]

    @staticmethod
    def _format_cue_refs(cue_ids: list[int]) -> str:
        if not cue_ids:
            return "-"
        if len(cue_ids) == 1:
            return str(cue_ids[0])
        if cue_ids == list(range(cue_ids[0], cue_ids[-1] + 1)):
            return f"{cue_ids[0]}-{cue_ids[-1]}"
        return ", ".join(str(cue_id) for cue_id in cue_ids)
