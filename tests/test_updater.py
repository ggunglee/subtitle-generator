from pathlib import Path

from updater import find_package_root, resolve_package_source, update_tree


def _make_package(root: Path, app_text: str = "app") -> None:
    (root / "YouTube Subtitle Translator").mkdir(parents=True)
    (root / "YouTube Subtitle Translator" / "app.txt").write_text(app_text, encoding="utf-8")
    (root / "chrome-extension").mkdir()
    (root / "chrome-extension" / "popup.txt").write_text("popup", encoding="utf-8")
    (root / "register_yst_protocol.bat").write_text("bat", encoding="utf-8")
    (root / "register_yst_protocol.ps1").write_text("ps1", encoding="utf-8")


def test_find_package_root_inside_extracted_folder(tmp_path: Path) -> None:
    package = tmp_path / "package"
    _make_package(package)

    assert find_package_root(tmp_path) == package


def test_update_tree_preserves_user_files_and_removes_stale_files(tmp_path: Path) -> None:
    source = tmp_path / "source"
    target = tmp_path / "target"
    _make_package(source, app_text="new")
    _make_package(target, app_text="old")
    (target / "config.json").write_text("keep", encoding="utf-8")
    (target / "exports").mkdir()
    (target / "YouTube Subtitle Translator" / "old.dll").write_text("stale", encoding="utf-8")

    update_tree(source, target)

    assert (target / "YouTube Subtitle Translator" / "app.txt").read_text(encoding="utf-8") == "new"
    assert (target / "config.json").read_text(encoding="utf-8") == "keep"
    assert (target / "exports").exists()
    assert not (target / "YouTube Subtitle Translator" / "old.dll").exists()


def test_resolve_package_source_accepts_local_zip_argument(tmp_path: Path) -> None:
    package_zip = tmp_path / "package.zip"
    package_zip.write_text("zip", encoding="utf-8")

    assert resolve_package_source(str(package_zip)) == package_zip
