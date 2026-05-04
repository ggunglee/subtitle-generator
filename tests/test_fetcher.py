from yt_subtitle_aligner.core.models import SubtitleTrack, TrackListResult
from yt_subtitle_aligner.services.fetcher import YouTubeSubtitleFetcher


class _Snippet:
    def __init__(self, start: float, duration: float, text: str) -> None:
        self.start = start
        self.duration = duration
        self.text = text


class _Transcript:
    def fetch(self, preserve_formatting: bool = False):
        return [
            _Snippet(1.0, 3.0, "first"),
            _Snippet(2.5, 1.0, "second"),
        ]


class _TranscriptList:
    def find_manually_created_transcript(self, language_codes):
        return _Transcript()


class _Api:
    def list(self, video_id: str):
        return _TranscriptList()


def test_fetch_segments_clamps_duration_to_next_cue_start() -> None:
    fetcher = YouTubeSubtitleFetcher()
    fetcher.api = _Api()
    fetcher.list_tracks = lambda _url: TrackListResult(
        video_id="video-id",
        video_title="Video",
        source_language="English",
        tracks=[
            SubtitleTrack(
                track_id="en:manual",
                language_code="en",
                language_label="English",
                is_generated=False,
            )
        ],
    )

    _video_id, _title, _track, segments = fetcher.fetch_segments("https://youtu.be/video-id")

    assert segments[0].start_sec == 1.0
    assert segments[0].end_sec == 2.5
    assert segments[1].start_sec == 2.5
    assert segments[1].end_sec == 3.5
