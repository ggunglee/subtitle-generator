from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from yt_subtitle_aligner import __version__


GITHUB_REPO = "ggunglee/subtitle-generator"
LATEST_RELEASE_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
PACKAGE_ASSET_HINTS = ("Package.zip", "package.zip", ".zip")
UPDATER_NAMES = ("YouTube Subtitle Translator Updater.exe", "updater.exe")


@dataclass(frozen=True, slots=True)
class UpdateInfo:
    version: str
    download_url: str
    notes: str = ""


class GitHubUpdateChecker:
    def __init__(self, current_version: str = __version__) -> None:
        self.current_version = current_version

    def check_latest(self) -> UpdateInfo | None:
        request = Request(
            LATEST_RELEASE_URL,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "YouTube-Subtitle-Translator",
            },
        )
        try:
            with urlopen(request, timeout=7) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (OSError, HTTPError, URLError, json.JSONDecodeError):
            return None

        tag_name = str(payload.get("tag_name") or "").strip()
        if not tag_name or not is_newer_version(tag_name, self.current_version):
            return None

        download_url = select_package_asset_url(payload.get("assets") or [])
        if not download_url:
            return None

        return UpdateInfo(
            version=tag_name,
            download_url=download_url,
            notes=str(payload.get("body") or ""),
        )

    def launch_updater(self, info: UpdateInfo) -> bool:
        updater_path = find_updater_path()
        package_root = find_package_root_for_running_app()
        if not updater_path or not package_root:
            return False

        args = [
            str(updater_path),
            "--url",
            info.download_url,
            "--target",
            str(package_root),
            "--wait-pid",
            str(os.getpid()),
        ]
        creationflags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        subprocess.Popen(args, creationflags=creationflags)
        return True


def select_package_asset_url(assets: list) -> str:
    candidates = [
        asset
        for asset in assets
        if isinstance(asset, dict) and str(asset.get("browser_download_url") or "")
    ]
    for hint in PACKAGE_ASSET_HINTS:
        for asset in candidates:
            name = str(asset.get("name") or "")
            if hint.lower() in name.lower():
                return str(asset["browser_download_url"])
    return ""


def is_newer_version(candidate: str, current: str) -> bool:
    candidate_parts = version_parts(candidate)
    current_parts = version_parts(current)
    if not candidate_parts:
        return False
    return candidate_parts > current_parts


def version_parts(value: str) -> tuple[int, ...]:
    cleaned = value.strip().lower().lstrip("v")
    parts = [int(part) for part in re.findall(r"\d+", cleaned)]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def find_updater_path() -> Path | None:
    roots = candidate_roots()
    for root in roots:
        for name in UPDATER_NAMES:
            path = root / name
            if path.exists():
                return path
    return None


def find_package_root_for_running_app() -> Path | None:
    for root in candidate_roots():
        if is_package_root(root):
            return root
        if root.name == "YouTube Subtitle Translator" and is_package_root(root.parent):
            return root.parent
    return None


def candidate_roots() -> list[Path]:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        return [exe_dir, exe_dir.parent]
    project_root = Path(__file__).resolve().parents[3]
    return [project_root, project_root / "dist" / "YouTube Subtitle Translator Package"]


def is_package_root(path: Path) -> bool:
    return (
        (path / "register_yst_protocol.bat").exists()
        and (path / "chrome-extension").exists()
        and (path / "YouTube Subtitle Translator").exists()
    )
