from __future__ import annotations

from yt_subtitle_aligner.core.models import ExportRequest
from yt_subtitle_aligner.exporters.base import BaseExporter


class TxtExporter(BaseExporter):
    def render(self, request: ExportRequest) -> str:
        blocks: list[str] = []
        for segment in request.segments:
            lines = self.segment_lines(segment, request)
            if lines:
                blocks.append("\n".join(lines))
        return "\n\n".join(blocks).strip() + ("\n" if blocks else "")
