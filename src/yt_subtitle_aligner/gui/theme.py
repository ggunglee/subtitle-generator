from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from yt_subtitle_aligner.core.paths import get_app_base_dir, get_resource_root


MBC_PURPLE = "#7742CC"
MBC_PURPLE_LIGHT = "#A193EA"
MBC_PURPLE_DARK = "#29153C"
MBC_BLUE = "#4664E6"
MBC_BLUE_DARK = "#3232C8"
SURFACE = "#F5F1FF"
TEXT_PRIMARY = "#1B163B"
TEXT_SECONDARY = "#5E4E8A"
BORDER = "#CBB9F4"


def apply_app_theme(app: QApplication) -> None:
    _load_local_fonts()
    app.setFont(build_body_font())
    app.setStyleSheet(_build_stylesheet())


def _load_local_fonts() -> None:
    roots = [get_resource_root(), get_app_base_dir()]
    seen: set[Path] = set()
    for root in roots:
        for folder_name in ("fonts", "assets/fonts"):
            folder = root / folder_name
            if not folder.exists():
                continue
            for path in folder.rglob("*"):
                if path in seen:
                    continue
                if path.suffix.lower() in {".ttf", ".otf"}:
                    QFontDatabase.addApplicationFont(str(path))
                    seen.add(path)


def _font_families() -> dict[str, str]:
    return {
        family.lower(): family
        for family in QFontDatabase.families()
    }


def build_body_font() -> QFont:
    families = _font_families()
    preferred = [
        "NanumGothic",
        "Nanum Gothic",
        "나눔고딕",
        "Malgun Gothic",
        "맑은 고딕",
        "Apple SD Gothic Neo",
        "Noto Sans CJK KR",
        "Noto Sans KR",
    ]
    for name in preferred:
        actual = families.get(name.lower())
        if actual:
            font = QFont(actual, 10)
            font.setWeight(QFont.Normal)
            return font
    fallback = QFont("Sans Serif", 10)
    fallback.setWeight(QFont.Normal)
    return fallback


def build_brand_font(point_size: int = 24) -> QFont:
    families = _font_families()
    preferred = [
        "MBC 1961",
        "MBC 1961Gulim",
        "MBC 1961 OTF",
        "MBC 1961 OTF Medium",
    ]
    for name in preferred:
        actual = families.get(name.lower())
        if actual:
            font = QFont(actual, point_size)
            font.setWeight(QFont.DemiBold)
            return font
    fallback = build_body_font()
    fallback.setPointSize(point_size)
    fallback.setWeight(QFont.DemiBold)
    return fallback


def _build_stylesheet() -> str:
    return f"""
    QWidget {{
        background: {SURFACE};
        color: {TEXT_PRIMARY};
        selection-background-color: {MBC_PURPLE};
        selection-color: white;
    }}
    QMainWindow {{
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 1,
            stop: 0 {SURFACE},
            stop: 0.45 #EFE7FF,
            stop: 1 #DDD1FF
        );
    }}
    QGroupBox {{
        background: rgba(255, 255, 255, 0.82);
        border: 1px solid {BORDER};
        border-radius: 18px;
        margin-top: 14px;
        padding: 18px 14px 14px 14px;
        font-size: 12px;
        font-weight: 500;
        color: {MBC_PURPLE_DARK};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 8px;
        color: {MBC_PURPLE};
        background: transparent;
    }}
    QLabel {{
        background: transparent;
        color: {TEXT_PRIMARY};
    }}
    QLineEdit, QComboBox, QPlainTextEdit {{
        background: white;
        border: 1px solid {BORDER};
        border-radius: 12px;
        padding: 8px 10px;
        color: {TEXT_PRIMARY};
    }}
    QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{
        border: 2px solid {MBC_PURPLE};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QPushButton {{
        background: {MBC_PURPLE};
        color: white;
        border: none;
        border-radius: 12px;
        padding: 9px 14px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background: {MBC_BLUE_DARK};
    }}
    QPushButton:pressed {{
        background: {MBC_PURPLE_DARK};
    }}
    QPushButton:disabled {{
        background: #B9A9E1;
        color: #F5F2FB;
    }}
    QProgressBar {{
        background: white;
        border: 1px solid {BORDER};
        border-radius: 11px;
        text-align: center;
        min-height: 24px;
        color: {MBC_PURPLE_DARK};
        font-weight: 500;
    }}
    QProgressBar::chunk {{
        border-radius: 10px;
        background: qlineargradient(
            x1: 0, y1: 0, x2: 1, y2: 0,
            stop: 0 {MBC_BLUE},
            stop: 0.55 {MBC_PURPLE},
            stop: 1 {MBC_PURPLE_DARK}
        );
    }}
    QScrollBar:vertical {{
        width: 12px;
        background: transparent;
        margin: 6px 0 6px 0;
    }}
    QScrollBar::handle:vertical {{
        background: {MBC_PURPLE_LIGHT};
        border-radius: 6px;
        min-height: 28px;
    }}
    """
