from yt_subtitle_aligner.app import extract_initial_url


def test_extract_initial_url_from_plain_youtube_url() -> None:
    assert extract_initial_url(["https://www.youtube.com/watch?v=abc123"]) == "https://www.youtube.com/watch?v=abc123"


def test_extract_initial_url_from_custom_protocol() -> None:
    assert (
        extract_initial_url(["yst://open?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3Dabc123"])
        == "https://www.youtube.com/watch?v=abc123"
    )
