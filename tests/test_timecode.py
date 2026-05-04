from yt_subtitle_aligner.core.timecode import format_timestamp, srt_range


def test_format_timestamp_default_style() -> None:
    assert format_timestamp(65.432) == "00:01:05.432"


def test_format_timestamp_srt_style() -> None:
    assert format_timestamp(65.432, srt=True) == "00:01:05,432"


def test_srt_range() -> None:
    assert srt_range(1.0, 2.25) == "00:00:01,000 --> 00:00:02,250"
