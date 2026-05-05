from __future__ import annotations

import sys
import os
from pathlib import Path


def get_app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def get_resource_root() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return get_app_base_dir()


def get_user_data_dir() -> Path:
    appdata = os.environ.get("LOCALAPPDATA")
    if appdata:
        base = Path(appdata) / "YouTube Subtitle Translator"
    else:
        base = get_app_base_dir() / ".user-data"
    base.mkdir(parents=True, exist_ok=True)
    return base
