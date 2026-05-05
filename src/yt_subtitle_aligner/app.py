from __future__ import annotations

import sys
from urllib.parse import parse_qs, unquote, urlparse

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from yt_subtitle_aligner.config.settings import load_settings
from yt_subtitle_aligner.core.paths import get_resource_root
from yt_subtitle_aligner.gui.main_window import MainWindow
from yt_subtitle_aligner.gui.theme import apply_app_theme


def extract_initial_url(args: list[str]) -> str | None:
    for arg in args:
        if arg.startswith(("http://", "https://")):
            return arg
        if arg.startswith("yst://"):
            parsed = urlparse(arg)
            query = parse_qs(parsed.query)
            url_values = query.get("url")
            if url_values:
                return unquote(url_values[0])
    return None


def main() -> int:
    app = QApplication(sys.argv)
    icon_path = get_resource_root() / "design" / "app_icon.ico"
    if not icon_path.exists():
        icon_path = get_resource_root() / "build_assets" / "design" / "app_icon.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    apply_app_theme(app)
    settings = load_settings()
    window = MainWindow(settings=settings, initial_url=extract_initial_url(sys.argv[1:]))
    window.show()
    return app.exec()
