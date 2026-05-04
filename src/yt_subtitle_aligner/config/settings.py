from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from yt_subtitle_aligner.core.paths import get_app_base_dir, get_resource_root


@dataclass(slots=True)
class GroupingSettings:
    max_gap_sec: float = 1.2
    max_duration_sec: float = 12.0
    max_chars: int = 120
    prefer_sentence_final_punctuation: bool = True
    dedupe_identical_consecutive_cues: bool = True


@dataclass(slots=True)
class TranslationSettings:
    provider: str = "google"
    target_language: str = "ko"


@dataclass(slots=True)
class ExportSettings:
    default_format: str = "txt"
    default_translation_mode: str = "bilingual_source_ko"
    default_output_mode: str = "raw_cue"


@dataclass(slots=True)
class AppSettings:
    grouping: GroupingSettings = field(default_factory=GroupingSettings)
    translation: TranslationSettings = field(default_factory=TranslationSettings)
    export: ExportSettings = field(default_factory=ExportSettings)


def load_settings(path: str | Path | None = None) -> AppSettings:
    if path:
        candidates = [Path(path)]
    else:
        candidates = [
            get_app_base_dir() / "config.json",
            get_resource_root() / "config.json",
        ]

    candidate = next((item for item in candidates if item.exists()), None)
    if candidate is None:
        return AppSettings()

    data = json.loads(candidate.read_text(encoding="utf-8"))
    grouping_data = data.get("grouping", {})
    translation_data = data.get("translation", {})
    export_data = data.get("export", {})

    return AppSettings(
        grouping=GroupingSettings(
            max_gap_sec=grouping_data.get("max_gap_sec", 1.2),
            max_duration_sec=grouping_data.get("max_duration_sec", 12.0),
            max_chars=grouping_data.get("max_chars", 120),
            prefer_sentence_final_punctuation=grouping_data.get("prefer_sentence_final_punctuation", True),
            dedupe_identical_consecutive_cues=grouping_data.get("dedupe_identical_consecutive_cues", True),
        ),
        translation=TranslationSettings(
            provider=translation_data.get("provider", "google"),
            target_language=translation_data.get("target_language", "ko"),
        ),
        export=ExportSettings(
            default_format=export_data.get("default_format", "txt"),
            default_translation_mode=export_data.get("default_translation_mode", "bilingual_source_ko"),
            default_output_mode=export_data.get("default_output_mode", "raw_cue"),
        ),
    )
