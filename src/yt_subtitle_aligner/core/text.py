from __future__ import annotations

import re


_SPACE_RE = re.compile(r"\s+")


def normalize_subtitle_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\n", " ")
    return _SPACE_RE.sub(" ", text).strip()


def is_obvious_duplicate(previous_text: str, current_text: str) -> bool:
    return bool(previous_text) and previous_text == current_text
