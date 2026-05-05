from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from yt_subtitle_aligner.core.paths import get_app_base_dir, get_resource_root, get_user_data_dir


USER_PREFERENCES_FILE = "user-preferences.json"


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
    gemini_model: str = "gemini-2.5-flash-lite"
    gemini_daily_char_budget: int = 200_000
    gemini_batch_char_limit: int = 12_000


@dataclass(slots=True)
class ExportSettings:
    default_format: str = "txt"
    default_translation_mode: str = "bilingual_source_ko"
    default_output_mode: str = "raw_cue"
    last_output_dir: str = ""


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
            gemini_model=translation_data.get("gemini_model", "gemini-2.5-flash-lite"),
            gemini_daily_char_budget=translation_data.get("gemini_daily_char_budget", 200_000),
            gemini_batch_char_limit=translation_data.get("gemini_batch_char_limit", 12_000),
        ),
        export=ExportSettings(
            default_format=export_data.get("default_format", "txt"),
            default_translation_mode=export_data.get("default_translation_mode", "bilingual_source_ko"),
            default_output_mode=export_data.get("default_output_mode", "raw_cue"),
            last_output_dir=export_data.get("last_output_dir", ""),
        ),
    )


def load_user_preferences() -> dict:
    path = get_user_data_dir() / USER_PREFERENCES_FILE
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def save_user_preference(section: str, key: str, value) -> None:
    payload = load_user_preferences()
    section_payload = payload.get(section)
    if not isinstance(section_payload, dict):
        section_payload = {}
    section_payload[key] = value
    payload[section] = section_payload

    path = get_user_data_dir() / USER_PREFERENCES_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def get_saved_output_dir(settings: AppSettings | None = None) -> Path:
    preferences = load_user_preferences()
    export_preferences = preferences.get("export")
    if isinstance(export_preferences, dict):
        saved = str(export_preferences.get("last_output_dir") or "").strip()
        if saved:
            return Path(saved)

    if settings and settings.export.last_output_dir:
        return Path(settings.export.last_output_dir)

    return get_app_base_dir() / "exports"


def save_output_dir(path: str | Path) -> None:
    save_user_preference("export", "last_output_dir", str(path))


def get_saved_gemini_api_key() -> str:
    preferences = load_user_preferences()
    translation_preferences = preferences.get("translation")
    if isinstance(translation_preferences, dict):
        return str(translation_preferences.get("gemini_api_key") or "")
    return ""


def save_gemini_api_key(api_key: str) -> None:
    save_user_preference("translation", "gemini_api_key", api_key.strip())
