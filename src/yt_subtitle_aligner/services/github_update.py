import json
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from yt_subtitle_aligner import __version__

CURRENT_VERSION = f"v{__version__}"
GITHUB_REPO = "ggunglee/subtitle-generator"

class GitHubUpdater:
    def check_for_updates(self) -> dict | None:
        """GitHub API로 최신 릴리즈 정보를 확인합니다."""
        url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
        req = Request(url, headers={"Accept": "application/vnd.github.v3+json"})
        
        try:
            # 5초 타임아웃으로 UI 멈춤 현상 방지
            with urlopen(req, timeout=5) as response:
                data = json.loads(response.read().decode())
                latest_version = data.get("tag_name", "")
                
                if latest_version and latest_version != CURRENT_VERSION:
                    zip_url = None
                    for asset in data.get("assets", []):
                        if asset["name"].endswith(".zip"):
                            zip_url = asset["browser_download_url"]
                            break
                            
                    if zip_url:
                        return {
                            "version": latest_version,
                            "url": zip_url,
                            "notes": data.get("body", "")
                        }
        except Exception as e:
            print(f"Update check failed: {e}")
            
        return None

    def launch_updater(self, zip_url: str) -> bool:
        """updater.exe를 완전히 독립된 새 창으로 실행합니다."""
        if getattr(sys, 'frozen', False):
            base_dir = Path(sys.executable).parent
        else:
            base_dir = Path(__file__).resolve().parent.parent.parent.parent

        # 빌드된 업데이터 exe 파일 이름 (UPDATER_NAMES에 맞춰서)
        updater_path = base_dir / "YouTube Subtitle Translator Updater.exe"
        if not updater_path.exists():
            updater_path = base_dir / "updater.exe"
            
        if updater_path.exists():
            # CREATE_NEW_CONSOLE을 사용하여 메인 앱 종료 시에도 자식 프로세스가 죽지 않고 새 창에서 유지되도록 함
            subprocess.Popen(
                [str(updater_path), "--url", zip_url],
                creationflags=subprocess.CREATE_NEW_CONSOLE
            )
            return True
        return False
