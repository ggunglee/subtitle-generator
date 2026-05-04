from __future__ import annotations

from yt_subtitle_aligner.exporters.srt_exporter import SrtExporter
from yt_subtitle_aligner.exporters.txt_exporter import TxtExporter


def create_exporter(export_format: str):
    if export_format == "txt":
        return TxtExporter()
    if export_format == "srt":
        return SrtExporter()
    raise ValueError(f"unsupported export format: {export_format}")
