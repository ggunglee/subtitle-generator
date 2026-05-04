from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from yt_subtitle_aligner.core.errors import ValidationError


def extract_video_id(url: str) -> str:
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()

    if not host:
        raise ValidationError("유효한 YouTube URL이 아닙니다.")

    if "youtu.be" in host:
        video_id = parsed.path.strip("/").split("/")[0]
        if video_id:
            return video_id

    if "youtube.com" in host:
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
            if video_id:
                return video_id
        if parsed.path.startswith("/shorts/") or parsed.path.startswith("/embed/"):
            video_id = parsed.path.strip("/").split("/")[1]
            if video_id:
                return video_id

    raise ValidationError("YouTube video ID를 URL에서 찾지 못했습니다.")
