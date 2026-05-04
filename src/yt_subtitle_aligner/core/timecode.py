from __future__ import annotations


def format_timestamp(seconds: float, srt: bool = False) -> str:
    if seconds < 0:
        raise ValueError("seconds must be non-negative")

    total_millis = round(seconds * 1000)
    hours, remainder = divmod(total_millis, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)

    separator = "," if srt else "."
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{separator}{millis:03d}"


def srt_range(start_sec: float, end_sec: float) -> str:
    return f"{format_timestamp(start_sec, srt=True)} --> {format_timestamp(end_sec, srt=True)}"


def bracket_range(start_tc: str, end_tc: str) -> str:
    return f"[{start_tc} --> {end_tc}]"
