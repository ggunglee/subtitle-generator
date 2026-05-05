from pathlib import Path

from yt_subtitle_aligner.config.settings import (
    AppSettings,
    get_saved_gemini_api_key,
    get_saved_output_dir,
    save_gemini_api_key,
    save_output_dir,
)


def test_saved_output_dir_round_trips(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    output_dir = tmp_path / "exports-here"

    save_output_dir(output_dir)

    assert get_saved_output_dir() == output_dir


def test_saved_output_dir_falls_back_to_config_value(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    settings = AppSettings()
    settings.export.last_output_dir = str(tmp_path / "configured")

    assert get_saved_output_dir(settings) == tmp_path / "configured"


def test_saved_gemini_api_key_round_trips(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    save_gemini_api_key("  abc123  ")

    assert get_saved_gemini_api_key() == "abc123"
