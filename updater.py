from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlretrieve


EMBEDDED_PACKAGE_NAMES = (
    "YouTube Subtitle Translator Package.zip",
    "YouTube.Subtitle.Translator.Package.zip",
    "update-package.zip",
)
PACKAGE_ROOT_MARKERS = (
    "register_yst_protocol.bat",
    "register_yst_protocol.ps1",
    "chrome-extension",
    "YouTube Subtitle Translator",
)
PRESERVE_NAMES = {
    "config.json",
    "exports",
    "gemini-usage.json",
    "translation-cache.json",
    "user-preferences.json",
}
UPDATER_NAMES = {
    "YouTube Subtitle Translator Updater.exe",
    "updater.exe",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Update YouTube Subtitle Translator in-place.")
    parser.add_argument("--url", default="", help="Optional package zip URL fallback")
    parser.add_argument("--target", default="", help="Existing package folder to update")
    parser.add_argument("--zip", default="", help="Optional local package zip path")
    parser.add_argument("--wait-pid", type=int, default=0, help="Wait for this process id to exit before replacing files")
    args = parser.parse_args(argv)

    print("YouTube Subtitle Translator Updater")
    print("-----------------------------------")
    print("업데이트 중에는 자막 생성기 프로그램을 닫아주세요.")

    target = Path(args.target).expanduser() if args.target else detect_install_root()
    if not target:
        print("설치 폴더를 찾지 못했습니다.")
        print("업데이트 exe를 기존 'YouTube Subtitle Translator Package' 폴더 안에 넣고 다시 실행해주세요.")
        return 2

    target = target.resolve()
    print(f"업데이트 대상: {target}")
    if not is_package_root(target):
        print("대상 폴더가 자막 생성기 패키지 폴더처럼 보이지 않습니다.")
        print("register_yst_protocol.bat, chrome-extension, YouTube Subtitle Translator 폴더가 있는 위치에서 실행해주세요.")
        return 2

    if args.wait_pid:
        print("실행 중인 자막 생성기가 종료되기를 기다리는 중...")
        wait_for_process_exit(args.wait_pid)

    with tempfile.TemporaryDirectory(prefix="yst-update-") as temp_dir:
        temp_path = Path(temp_dir)
        zip_path = temp_path / "package.zip"
        extract_path = temp_path / "package"

        package_source = resolve_package_source(args.zip)
        if package_source:
            print(f"내장 패키지 사용: {package_source.name}")
            shutil.copy2(package_source, zip_path)
        elif args.url:
            try:
                print(f"다운로드: {args.url}")
                urlretrieve(args.url, zip_path)
            except (OSError, HTTPError, URLError) as exc:
                print(f"다운로드 실패: {exc}")
                return 1
        else:
            print("업데이트 패키지를 찾지 못했습니다.")
            print("배포용 updater exe를 다시 만들거나 --zip 옵션으로 패키지 zip을 지정해주세요.")
            return 1

        try:
            print("압축 해제 중...")
            with zipfile.ZipFile(zip_path) as archive:
                archive.extractall(extract_path)
        except (OSError, zipfile.BadZipFile) as exc:
            print(f"압축 해제 실패: {exc}")
            return 1

        source = find_package_root(extract_path)
        if not source:
            print("zip 안에서 패키지 루트 폴더를 찾지 못했습니다.")
            return 1

        try:
            print("파일 복사 중...")
            update_tree(source, target)
        except OSError as exc:
            print(f"업데이트 실패: {exc}")
            print("자막 생성기 프로그램이나 출력 폴더 창을 닫은 뒤 다시 실행해주세요.")
            return 1

    print("업데이트 완료!")
    print("필요하면 register_yst_protocol.bat을 다시 실행해주세요.")
    pause_if_interactive()
    return 0


def detect_install_root() -> Path | None:
    current = executable_dir()
    if is_package_root(current):
        return current
    if current.name == "YouTube Subtitle Translator" and is_package_root(current.parent):
        return current.parent
    if is_package_root(current.parent):
        return current.parent
    return None


def executable_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent


def resolve_package_source(zip_arg: str) -> Path | None:
    if zip_arg:
        path = Path(zip_arg).expanduser().resolve()
        return path if path.exists() else None

    roots = [resource_root(), executable_dir()]
    for root in roots:
        for name in EMBEDDED_PACKAGE_NAMES:
            candidate = root / name
            if candidate.exists():
                return candidate
    return None


def is_package_root(path: Path) -> bool:
    return all((path / marker).exists() for marker in PACKAGE_ROOT_MARKERS)


def find_package_root(extracted: Path) -> Path | None:
    if is_package_root(extracted):
        return extracted
    for child in extracted.iterdir():
        if child.is_dir() and is_package_root(child):
            return child
    return None


def update_tree(source: Path, target: Path) -> None:
    for item in source.iterdir():
        if should_preserve(item.name):
            continue
        destination = target / item.name
        copy_item(item, destination)


def should_preserve(name: str) -> bool:
    return name in PRESERVE_NAMES or name in UPDATER_NAMES


def copy_item(source: Path, destination: Path) -> None:
    if source.is_dir():
        destination.mkdir(parents=True, exist_ok=True)
        for child in source.iterdir():
            if should_preserve(child.name):
                continue
            copy_item(child, destination / child.name)
        remove_stale_items(source, destination)
        return

    destination.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            shutil.copy2(source, destination)
            return
        except PermissionError:
            if attempt == 2:
                raise
            time.sleep(1)


def remove_stale_items(source: Path, destination: Path) -> None:
    source_names = {item.name for item in source.iterdir()}
    for item in destination.iterdir():
        if should_preserve(item.name) or item.name in source_names:
            continue
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()


def pause_if_interactive() -> None:
    if os.environ.get("YST_UPDATER_NO_PAUSE"):
        return
    try:
        input("Enter를 누르면 닫습니다...")
    except EOFError:
        pass


def wait_for_process_exit(pid: int, timeout_sec: int = 30) -> None:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if not process_exists(pid):
            return
        time.sleep(0.5)


def process_exists(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        if os.name == "nt":
            return _windows_process_exists(pid)
        return False
    return True


def _windows_process_exists(pid: int) -> bool:
    try:
        import ctypes

        process = ctypes.windll.kernel32.OpenProcess(0x00100000, False, pid)
        if not process:
            return False
        ctypes.windll.kernel32.CloseHandle(process)
        return True
    except Exception:
        return False


if __name__ == "__main__":
    raise SystemExit(main())
