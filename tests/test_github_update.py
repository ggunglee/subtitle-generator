from yt_subtitle_aligner.services.github_update import (
    is_newer_version,
    select_package_asset_url,
    version_parts,
)


def test_version_parts_normalizes_tags() -> None:
    assert version_parts("v1.2") == (1, 2, 0)
    assert version_parts("release-10.4.31") == (10, 4, 31)


def test_is_newer_version() -> None:
    assert is_newer_version("v0.5.1", "0.5.0")
    assert is_newer_version("1.0.0", "0.9.9")
    assert not is_newer_version("v0.5.0", "0.5.0")
    assert not is_newer_version("v0.4.9", "0.5.0")


def test_select_package_asset_url_prefers_package_zip() -> None:
    assets = [
        {"name": "source.zip", "browser_download_url": "https://example.com/source.zip"},
        {
            "name": "YouTube Subtitle Translator Package.zip",
            "browser_download_url": "https://example.com/package.zip",
        },
    ]

    assert select_package_asset_url(assets) == "https://example.com/package.zip"


def test_select_package_asset_url_ignores_assets_without_download_url() -> None:
    assets = [{"name": "YouTube Subtitle Translator Package.zip"}]

    assert select_package_asset_url(assets) == ""
