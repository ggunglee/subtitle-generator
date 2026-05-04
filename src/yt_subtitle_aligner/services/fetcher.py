from __future__ import annotations

import json
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    IpBlocked,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    YouTubeTranscriptApiException,
)

from yt_subtitle_aligner.core.errors import FetchError
from yt_subtitle_aligner.core.models import Segment, SubtitleTrack, TrackListResult
from yt_subtitle_aligner.core.text import normalize_subtitle_text
from yt_subtitle_aligner.core.url_utils import extract_video_id


class YouTubeSubtitleFetcher:
    def __init__(self) -> None:
        self.api = YouTubeTranscriptApi()

    def list_tracks(self, youtube_url: str) -> TrackListResult:
        video_id = extract_video_id(youtube_url)
        video_title = self._fetch_video_title(video_id)
        try:
            transcript_list = self.api.list(video_id)
        except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable) as exc:
            raise FetchError("이 영상에서는 사용 가능한 자막을 찾지 못했습니다.") from exc
        except (RequestBlocked, IpBlocked) as exc:
            raise FetchError("YouTube 요청이 차단되었습니다. 잠시 후 다시 시도해주세요.") from exc
        except YouTubeTranscriptApiException as exc:
            raise FetchError(f"자막 목록 조회 실패: {exc}") from exc

        tracks: list[SubtitleTrack] = []
        for transcript in transcript_list:
            tracks.append(
                SubtitleTrack(
                    track_id=self._track_id(transcript.language_code, transcript.is_generated),
                    language_code=transcript.language_code,
                    language_label=transcript.language,
                    is_generated=transcript.is_generated,
                    is_translatable=transcript.is_translatable,
                )
            )

        tracks.sort(key=lambda track: (track.is_generated, track.language_label.lower()))
        source_language = tracks[0].language_label if tracks else None
        return TrackListResult(
            video_id=video_id,
            video_title=video_title,
            source_language=source_language,
            tracks=tracks,
        )

    def fetch_segments(
        self,
        youtube_url: str,
        selected_track_id: str | None = None,
    ) -> tuple[str, str, SubtitleTrack, list[Segment]]:
        track_result = self.list_tracks(youtube_url)
        if not track_result.tracks:
            raise FetchError("선택 가능한 자막 트랙이 없습니다.")

        track = self._choose_track(track_result.tracks, selected_track_id)

        try:
            transcript_list = self.api.list(track_result.video_id)
            transcript = self._find_transcript(transcript_list, track)
            fetched = transcript.fetch(preserve_formatting=False)
        except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable) as exc:
            raise FetchError("선택한 자막 트랙을 불러오지 못했습니다.") from exc
        except (RequestBlocked, IpBlocked) as exc:
            raise FetchError("YouTube 요청이 차단되었습니다. 잠시 후 다시 시도해주세요.") from exc
        except YouTubeTranscriptApiException as exc:
            raise FetchError(f"자막 데이터 조회 실패: {exc}") from exc

        snippets = list(fetched)
        segments: list[Segment] = []
        for index, snippet in enumerate(snippets, start=1):
            start_sec = float(snippet.start)
            end_sec = start_sec + float(snippet.duration)
            if index < len(snippets):
                next_start_sec = float(snippets[index].start)
                end_sec = min(end_sec, next_start_sec)
            end_sec = max(start_sec, end_sec)
            raw_text = str(snippet.text)
            display_text = normalize_subtitle_text(raw_text)
            segments.append(
                Segment(
                    segment_id=index,
                    start_sec=start_sec,
                    end_sec=end_sec,
                    source_text_raw=raw_text,
                    source_text_display=display_text,
                    source_cue_ids=[index],
                    mode="raw_cue",
                )
            )

        return track_result.video_id, track_result.video_title, track, segments

    @staticmethod
    def _track_id(language_code: str, is_generated: bool) -> str:
        kind = "auto" if is_generated else "manual"
        return f"{language_code}:{kind}"

    @staticmethod
    def _choose_track(tracks: list[SubtitleTrack], selected_track_id: str | None) -> SubtitleTrack:
        if selected_track_id:
            for track in tracks:
                if track.track_id == selected_track_id:
                    return track
            raise FetchError("선택한 자막 트랙을 찾지 못했습니다.")

        manual_tracks = [track for track in tracks if not track.is_generated]
        return manual_tracks[0] if manual_tracks else tracks[0]

    def _find_transcript(self, transcript_list, track: SubtitleTrack):
        if track.is_generated:
            return transcript_list.find_generated_transcript([track.language_code])
        return transcript_list.find_manually_created_transcript([track.language_code])

    @staticmethod
    def _fetch_video_title(video_id: str) -> str:
        query = urlencode(
            {
                "url": f"https://www.youtube.com/watch?v={video_id}",
                "format": "json",
            }
        )
        url = f"https://www.youtube.com/oembed?{query}"
        try:
            with urlopen(url, timeout=8) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (OSError, URLError, json.JSONDecodeError):
            return video_id

        title = str(payload.get("title") or "").strip()
        return title or video_id
