from __future__ import annotations

from yt_subtitle_aligner.core.models import ExportRequest
from yt_subtitle_aligner.core.timecode import srt_range
from yt_subtitle_aligner.exporters.base import BaseExporter


class SrtExporter(BaseExporter):
    def render(self, request: ExportRequest) -> str:
        blocks: list[str] = []
        timings = _non_overlapping_timings(request.segments)
        for index, (segment, (start_sec, end_sec)) in enumerate(
            zip(request.segments, timings),
            start=1,
        ):
            body_lines = self.segment_lines(segment, request)
            if request.output_mode != "plain_text":
                if body_lines and body_lines[0].startswith("["):
                    body_lines = body_lines[1:]
                time_line = srt_range(start_sec, end_sec)
            else:
                time_line = srt_range(start_sec, end_sec)

            if not body_lines:
                continue

            block = "\n".join([str(index), time_line, *body_lines])
            blocks.append(block)

        return "\n\n".join(blocks).strip() + ("\n" if blocks else "")


def _non_overlapping_timings(segments) -> list[tuple[float, float]]:
    timings: list[tuple[float, float]] = []
    min_gap_sec = 0.001

    for index, segment in enumerate(segments):
        start_sec = max(0.0, segment.start_sec)
        end_sec = max(start_sec + min_gap_sec, segment.end_sec)

        if index + 1 < len(segments):
            next_start = max(0.0, segments[index + 1].start_sec)
            if end_sec >= next_start:
                adjusted_end = next_start - min_gap_sec
                if adjusted_end > start_sec:
                    end_sec = adjusted_end
                else:
                    end_sec = start_sec

        timings.append((start_sec, end_sec))

    return timings
