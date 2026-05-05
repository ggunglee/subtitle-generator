from __future__ import annotations

import os
import subprocess
from pathlib import Path
from threading import Event

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QSpacerItem,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from yt_subtitle_aligner.config.settings import (
    AppSettings,
    get_saved_gemini_api_key,
    get_saved_output_dir,
    save_gemini_api_key,
    save_output_dir,
)
from yt_subtitle_aligner.core.errors import SubtitleAlignerError, ValidationError
from yt_subtitle_aligner.core.models import (
    OUTPUT_MODE_LABELS,
    TRANSLATION_MODE_LABELS,
    ProcessRequest,
    TimeRange,
    TrackListResult,
)
from yt_subtitle_aligner.core.paths import get_app_base_dir, get_resource_root, get_user_data_dir
from yt_subtitle_aligner.gui.theme import (
    MBC_BLUE,
    MBC_PURPLE_DARK,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    build_body_font,
    build_brand_font,
)
from yt_subtitle_aligner.services.pipeline import SubtitleProcessingPipeline
from yt_subtitle_aligner.services.github_update import GitHubUpdateChecker, UpdateInfo
from yt_subtitle_aligner.services.translation import get_gemini_usage_summary


class WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)
    progress = Signal(int, str)


class Worker(QRunnable):
    def __init__(self, fn, *args, **kwargs) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()

    def run(self) -> None:
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # pragma: no cover
            self.signals.failed.emit(str(exc))
            return
        self.signals.finished.emit(result)


class MainWindow(QMainWindow):
    def __init__(self, settings: AppSettings | None = None, initial_url: str | None = None) -> None:
        super().__init__()
        self.settings = settings or AppSettings()
        self.pipeline = SubtitleProcessingPipeline(settings=self.settings)
        self.thread_pool = QThreadPool.globalInstance()
        self.track_result: TrackListResult | None = None
        self._is_populating_tracks = False
        self._estimate_request_id = 0
        self._update_check_in_progress = False
        self.cancel_event = Event()
        self.setWindowTitle("YouTube Subtitle Translator")
        self.resize(1120, 800)
        self._build_ui()
        QTimer.singleShot(1800, self._check_for_updates_silently)
        if initial_url:
            self.set_youtube_url(initial_url)
            QTimer.singleShot(0, self._load_tracks)

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(10)
        layout.addWidget(self._build_header(), 0)
        layout.addWidget(self._build_controls(), 0)
        layout.addWidget(self._build_preview(), 1)

    def _build_header(self) -> QWidget:
        card = QWidget()
        row = QHBoxLayout(card)
        row.setContentsMargins(4, 0, 4, 0)
        row.setSpacing(12)

        character = QLabel()
        character.setFixedSize(74, 74)
        character.setScaledContents(False)
        character.setStyleSheet("background: transparent;")
        image_path = get_resource_root() / "design" / "ci_cha_01.png"
        if not image_path.exists():
            image_path = get_resource_root() / "build_assets" / "design" / "ci_cha_01.png"
        if image_path.exists():
            pixmap = QPixmap(str(image_path))
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    74,
                    74,
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
                character.setPixmap(scaled)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(2)

        title = QLabel("YouTube Subtitle Translator")
        title.setFont(build_brand_font(24))
        title.setStyleSheet(f"color: {MBC_PURPLE_DARK};")

        description = QLabel("YouTube 자막을 가져와 정렬된 원문과 번역 결과를 빠르게 검수합니다.")
        description.setFont(build_body_font())
        description.setWordWrap(True)
        description.setStyleSheet("font-size: 11px;")

        title_col.addWidget(title)
        title_col.addWidget(description)

        side_note = QLabel("원문 추출, 병기 확인, 시간대별 검수까지 한 화면에서 처리합니다.")
        side_note.setFont(build_body_font())
        side_note.setWordWrap(True)
        side_note.setMaximumWidth(290)
        side_note.setStyleSheet(
            f"font-size: 11px; color: {TEXT_SECONDARY};"
        )

        row.addWidget(character, 0, Qt.AlignVCenter)
        row.addLayout(title_col, 1)
        row.addWidget(side_note, 0, Qt.AlignRight | Qt.AlignVCenter)
        return card

    def _build_controls(self) -> QGroupBox:
        box = QGroupBox("작업 설정")
        grid = QGridLayout(box)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://www.youtube.com/watch?v=...")

        self.track_selector = QComboBox()
        self.track_selector.currentIndexChanged.connect(self._on_track_selection_changed)
        self.track_selector.addItem("아직 로드되지 않음")

        self.source_lang_value = QLabel("-")
        self.source_lang_value.setStyleSheet(f"color: {MBC_BLUE}; font-weight: 500;")
        self.track_load_button = QPushButton("자막 불러오기")
        self.track_load_button.clicked.connect(self._load_tracks)

        self.output_mode = QComboBox()
        for key, label in OUTPUT_MODE_LABELS.items():
            self.output_mode.addItem(label, key)
        self.output_mode.setMinimumWidth(120)
        self.output_mode.setMaximumWidth(150)
        self._set_combo_by_data(self.output_mode, self.settings.export.default_output_mode)
        self.output_mode.currentIndexChanged.connect(self._schedule_gemini_estimate)

        self.translation_mode = QComboBox()
        for key, label in TRANSLATION_MODE_LABELS.items():
            self.translation_mode.addItem(label, key)
        self.translation_mode.setMinimumWidth(120)
        self.translation_mode.setMaximumWidth(170)
        self._set_combo_by_data(self.translation_mode, self.settings.export.default_translation_mode)
        self.translation_mode.currentIndexChanged.connect(self._schedule_gemini_estimate)

        self.translation_provider = QComboBox()
        self.translation_provider.addItem("기본 무료 번역", "google")
        self.translation_provider.addItem("고품질 Gemini", "gemini")
        self.translation_provider.setMinimumWidth(130)
        self.translation_provider.setMaximumWidth(160)
        self._set_combo_by_data(self.translation_provider, self.settings.translation.provider)
        self.translation_provider.currentIndexChanged.connect(self._update_gemini_controls)

        self.gemini_api_key = QLineEdit()
        self.gemini_api_key.setPlaceholderText("Gemini API 키")
        self.gemini_api_key.setEchoMode(QLineEdit.Password)
        self.gemini_api_key.setMinimumWidth(220)
        self.gemini_api_key.setText(get_saved_gemini_api_key())
        self.gemini_api_key.editingFinished.connect(self._save_gemini_api_key)

        self.gemini_key_button = QPushButton("무료 Gemini API 키 받기")
        self.gemini_key_button.clicked.connect(self._open_gemini_api_key_page)

        self.gemini_usage_value = QLabel("")
        self.gemini_usage_value.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 11px;")

        self.export_format = QComboBox()
        self.export_format.addItems(["txt", "srt"])
        self.export_format.setCurrentText(self.settings.export.default_format)
        self.export_format.setMinimumWidth(90)
        self.export_format.setMaximumWidth(110)

        self.start_time = QLineEdit()
        self.start_time.setPlaceholderText("00:00:00")
        self.start_time.editingFinished.connect(self._schedule_gemini_estimate)

        self.end_time = QLineEdit()
        self.end_time.setPlaceholderText("00:10:00")
        self.end_time.editingFinished.connect(self._schedule_gemini_estimate)

        self.output_dir_input = QLineEdit()
        self.output_dir_input.setPlaceholderText("내보낼 폴더 선택")
        self.output_dir_input.setMaximumWidth(280)
        default_output_dir = get_saved_output_dir(self.settings)
        default_output_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir_input.setText(str(default_output_dir))

        browse_button = QPushButton("폴더 선택")
        browse_button.clicked.connect(self._choose_output_dir)

        open_folder_button = QPushButton("폴더 열기")
        open_folder_button.clicked.connect(self._open_output_dir)

        self.source_only_button = QPushButton("원문만 저장")
        self.source_only_button.clicked.connect(self._run_source_only_pipeline)
        self.source_only_button.setMinimumHeight(42)
        self.source_only_button.setMinimumWidth(140)

        self.run_button = QPushButton("실행")
        self.run_button.clicked.connect(self._run_pipeline)
        self.run_button.setMinimumHeight(42)
        self.run_button.setMinimumWidth(110)

        self.cancel_button = QPushButton("중단")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self._cancel_work)
        self.cancel_button.setMinimumHeight(42)
        self.cancel_button.setMinimumWidth(110)
        self.cancel_button.setStyleSheet(
            f"QPushButton {{ background: {MBC_PURPLE_DARK}; color: white; border-radius: 12px; padding: 9px 14px; font-weight: 500; }}"
            f"QPushButton:hover {{ background: {TEXT_PRIMARY}; }}"
            "QPushButton:disabled { background: #8E82A8; color: #EDE7F7; }"
        )

        self.update_button = QPushButton("업데이트 확인")
        self.update_button.clicked.connect(self._check_for_updates_from_button)
        self.update_button.setMinimumHeight(42)
        self.update_button.setMinimumWidth(120)

        row = 0
        grid.addWidget(QLabel("YouTube URL"), row, 0)
        grid.addWidget(self.url_input, row, 1, 1, 4)
        grid.addWidget(self.track_load_button, row, 5)
        row += 1

        grid.addWidget(QLabel("자막 트랙"), row, 0)
        grid.addWidget(self.track_selector, row, 1)
        grid.addWidget(QLabel("소스 언어"), row, 2)
        grid.addWidget(self.source_lang_value, row, 3)
        row += 1

        grid.addWidget(QLabel("출력 모드"), row, 0)
        grid.addWidget(self.output_mode, row, 1)
        grid.addWidget(QLabel("번역 모드"), row, 2)
        grid.addWidget(self.translation_mode, row, 3)
        grid.addWidget(QLabel("내보내기 형식"), row, 4)
        grid.addWidget(self.export_format, row, 5)
        row += 1

        grid.addWidget(QLabel("번역 엔진"), row, 0)
        grid.addWidget(self.translation_provider, row, 1)
        grid.addWidget(QLabel("Gemini 키"), row, 2)
        grid.addWidget(self.gemini_api_key, row, 3, 1, 2)
        grid.addWidget(self.gemini_key_button, row, 5)
        row += 1

        grid.addWidget(QLabel("Gemini 사용량"), row, 0)
        grid.addWidget(self.gemini_usage_value, row, 1, 1, 5)
        row += 1

        grid.addWidget(QLabel("시작"), row, 0)
        grid.addWidget(self.start_time, row, 1)
        grid.addWidget(QLabel("종료"), row, 2)
        grid.addWidget(self.end_time, row, 3)
        grid.addWidget(QLabel("출력 폴더"), row, 4)
        grid.addWidget(self.output_dir_input, row, 5)
        row += 1

        file_row = QHBoxLayout()
        file_row.setSpacing(8)
        file_row.addWidget(browse_button)
        file_row.addWidget(open_folder_button)
        file_row.addItem(QSpacerItem(20, 20, QSizePolicy.Expanding, QSizePolicy.Minimum))
        grid.addLayout(file_row, row, 5, 1, 1)

        button_row = QHBoxLayout()
        button_row.setSpacing(12)
        button_row.addWidget(self.source_only_button)
        button_row.addWidget(self.run_button)
        button_row.addWidget(self.cancel_button)
        button_row.addWidget(self.update_button)
        button_row.addItem(QSpacerItem(20, 20, QSizePolicy.Expanding, QSizePolicy.Minimum))
        grid.addLayout(button_row, row, 1, 1, 3)

        self._update_gemini_controls()
        return box

    def _build_preview(self) -> QGroupBox:
        box = QGroupBox("미리보기")
        layout = QVBoxLayout(box)
        layout.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        progress_label = QLabel("진행률")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setFixedHeight(22)

        self.progress_status = QLabel("대기 중")
        self.progress_status.setFont(build_body_font())
        self.progress_status.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 11px;")

        top_row.addWidget(progress_label)
        top_row.addWidget(self.progress_bar, 1)
        top_row.addWidget(self.progress_status)

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.preview.setPlainText("처리 전 미리보기는 비어 있습니다.")

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.preview_search_input = QLineEdit()
        self.preview_search_input.setPlaceholderText("미리보기 검색")
        self.preview_search_input.returnPressed.connect(self._find_next_preview_match)
        search_button = QPushButton("검색")
        search_button.clicked.connect(self._find_next_preview_match)
        open_preview_button = QPushButton("메모장으로 열기")
        open_preview_button.clicked.connect(self._open_preview_in_notepad)
        search_row.addWidget(self.preview_search_input, 1)
        search_row.addWidget(search_button)
        search_row.addWidget(open_preview_button)

        self.reference_text = QPlainTextEdit()
        self.reference_text.setPlaceholderText("자막을 불러온 뒤 참고할 원문을 붙여넣으세요. 입력하면 번역 전에 자막 오탈자를 원문 기준으로 보정합니다.")
        self.reference_text.setMaximumHeight(76)

        self.status_log = QPlainTextEdit()
        self.status_log.setReadOnly(True)
        self.status_log.setMaximumHeight(60)
        self.status_log.appendPlainText("앱 초기화 완료")
        self.status_log.appendPlainText("YouTube URL 입력 후 '자막 불러오기'를 눌러주세요.")
        self.status_log.appendPlainText(f"기본 출력 폴더: {self.output_dir_input.text()}")

        reference_box = QWidget()
        reference_layout = QVBoxLayout(reference_box)
        reference_layout.setContentsMargins(0, 0, 0, 0)
        reference_layout.setSpacing(4)
        reference_layout.addWidget(QLabel("참고 원문"))
        reference_layout.addWidget(self.reference_text)

        splitter = QSplitter(Qt.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self.preview)
        splitter.addWidget(reference_box)
        splitter.addWidget(self.status_log)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([520, 86, 60])

        layout.addLayout(top_row)
        layout.addLayout(search_row)
        layout.addWidget(splitter, 1)
        return box

    def _choose_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "출력 폴더 선택")
        if folder:
            self.output_dir_input.setText(folder)
            save_output_dir(folder)
            self.status_log.appendPlainText(f"출력 폴더 선택: {folder}")

    def set_youtube_url(self, url: str) -> None:
        self.url_input.setText(url)
        self.status_log.appendPlainText("크롬 확장프로그램에서 URL을 가져왔습니다.")
        self.status_log.appendPlainText(url)

    def _open_output_dir(self) -> None:
        folder = self.output_dir_input.text().strip()
        if not folder:
            self.status_log.appendPlainText("먼저 출력 폴더를 선택해주세요.")
            return

        path = Path(folder)
        if not path.exists():
            self.status_log.appendPlainText(f"폴더가 아직 없습니다: {folder}")
            return

        save_output_dir(path)
        os.startfile(str(path))
        self.status_log.appendPlainText(f"폴더 열기: {folder}")

    def _open_gemini_api_key_page(self) -> None:
        QDesktopServices.openUrl(QUrl("https://aistudio.google.com/app/apikey"))
        self.status_log.appendPlainText("Google AI Studio API 키 페이지를 열었습니다.")
        self.status_log.appendPlainText("키를 만든 뒤 복사해서 Gemini 키 칸에 붙여넣고 번역 엔진을 '고품질 Gemini'로 선택해주세요.")

    def _save_gemini_api_key(self) -> None:
        save_gemini_api_key(self.gemini_api_key.text())

    def _check_for_updates_silently(self) -> None:
        self._start_update_check(show_no_update_message=False)

    def _check_for_updates_from_button(self) -> None:
        self._start_update_check(show_no_update_message=True)

    def _start_update_check(self, show_no_update_message: bool) -> None:
        if self._update_check_in_progress:
            return

        self._update_check_in_progress = True
        self.update_button.setEnabled(False)
        if show_no_update_message:
            self.status_log.appendPlainText("GitHub 최신 업데이트를 확인하는 중...")

        worker = Worker(self._check_latest_update_worker, show_no_update_message)
        worker.signals.finished.connect(self._on_update_check_finished)
        worker.signals.failed.connect(self._on_update_check_failed)
        self.thread_pool.start(worker)

    def _check_latest_update_worker(self, show_no_update_message: bool):
        checker = GitHubUpdateChecker()
        return show_no_update_message, checker, checker.check_latest()

    def _on_update_check_finished(self, payload) -> None:
        show_no_update_message, checker, update_info = payload
        self._update_check_in_progress = False
        self.update_button.setEnabled(True)

        if update_info is None:
            if show_no_update_message:
                self.status_log.appendPlainText("현재 최신 버전입니다.")
            return

        self._prompt_update_install(checker, update_info)

    def _on_update_check_failed(self, message: str) -> None:
        self._update_check_in_progress = False
        self.update_button.setEnabled(True)
        self.status_log.appendPlainText(f"업데이트 확인 실패: {message}")

    def _prompt_update_install(self, checker: GitHubUpdateChecker, update_info: UpdateInfo) -> None:
        answer = QMessageBox.question(
            self,
            "새 업데이트",
            f"새 버전 {update_info.version}이 있습니다.\n지금 업데이트할까요?\n\n업데이트를 시작하면 프로그램이 닫힙니다.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if answer != QMessageBox.Yes:
            self.status_log.appendPlainText("업데이트를 나중에 진행합니다.")
            return

        if not checker.launch_updater(update_info):
            QMessageBox.warning(
                self,
                "업데이트 실패",
                "업데이터 실행 파일을 찾지 못했습니다. 최신 패키지 ZIP으로 다시 설치해주세요.",
            )
            return

        self.status_log.appendPlainText("업데이터를 실행했습니다. 프로그램을 종료합니다.")
        QTimer.singleShot(300, self.close)

    def _update_gemini_controls(self) -> None:
        is_gemini = self.translation_provider.currentData() == "gemini"
        self.gemini_api_key.setEnabled(is_gemini)
        self.gemini_key_button.setEnabled(is_gemini)
        self._refresh_gemini_usage_label()

    def _refresh_gemini_usage_label(self) -> None:
        usage = get_gemini_usage_summary(self.settings.translation.gemini_daily_char_budget)
        self.gemini_usage_value.setText(
            f"오늘 이 앱에서 사용한 추정량 {usage.used_chars:,}자 / "
            f"안전 예산 {usage.daily_budget:,}자 "
            f"(남은 추정 {usage.remaining_chars:,}자, 실제 Google quota와 다를 수 있음)"
        )

    def _load_tracks(self) -> None:
        url = self.url_input.text().strip()
        if not url:
            self.status_log.appendPlainText("먼저 YouTube URL을 입력해주세요.")
            return

        self.status_log.appendPlainText("자막 트랙 조회 중...")
        worker = Worker(self.pipeline.list_tracks, url)
        worker.signals.finished.connect(self._on_tracks_loaded)
        worker.signals.failed.connect(self._on_worker_failed)
        self.thread_pool.start(worker)

    def _on_tracks_loaded(self, result: TrackListResult) -> None:
        self.track_result = result
        self._is_populating_tracks = True
        self.track_selector.clear()

        if not result.tracks:
            self._is_populating_tracks = False
            self.track_selector.addItem("사용 가능한 자막 없음")
            self.source_lang_value.setText("-")
            self.status_log.appendPlainText("사용 가능한 자막 트랙이 없습니다.")
            return

        for track in result.tracks:
            self.track_selector.addItem(track.display_name, track.track_id)

        self._is_populating_tracks = False
        self.source_lang_value.setText(result.source_language or "-")
        self.status_log.appendPlainText(f"자막 트랙 {len(result.tracks)}개를 찾았습니다. video_id={result.video_id}")

        self._schedule_gemini_estimate()

    def _on_track_selection_changed(self, _index: int) -> None:
        if self._is_populating_tracks:
            return
        self._schedule_gemini_estimate()

    def _schedule_gemini_estimate(self, *_args) -> None:
        if not self.track_result or not self.track_result.tracks:
            return
        QTimer.singleShot(150, self._estimate_gemini_usage_for_current_track)

    def _estimate_gemini_usage_for_current_track(self) -> None:
        if not self.track_result or not self.track_result.tracks:
            return
        if self.translation_mode.currentData() == "source_only":
            self._refresh_gemini_usage_label()
            return

        try:
            request = self._build_request()
        except SubtitleAlignerError as exc:
            self.status_log.appendPlainText(str(exc))
            return

        self._estimate_request_id += 1
        request_id = self._estimate_request_id
        self.gemini_usage_value.setText("Gemini 예상 사용량 계산 중...")
        worker = Worker(self._estimate_gemini_usage_worker, request_id, request)
        worker.signals.finished.connect(self._on_gemini_estimate_ready)
        worker.signals.failed.connect(self._on_gemini_estimate_failed)
        self.thread_pool.start(worker)

    def _estimate_gemini_usage_worker(self, request_id: int, request: ProcessRequest):
        return request_id, self.pipeline.estimate_gemini_usage(request)

    def _on_gemini_estimate_ready(self, payload) -> None:
        request_id, estimate = payload
        if request_id != self._estimate_request_id:
            return

        status = "예산 초과 가능" if estimate.exceeds_budget else "사용 가능"
        self.gemini_usage_value.setText(
            f"이번 Gemini 번역 예상 {estimate.estimated_chars:,}자 / "
            f"오늘 사용 {estimate.used_chars:,}자 / "
            f"안전 예산 {estimate.daily_budget:,}자 "
            f"(번역 후 남은 추정 {estimate.remaining_chars_after:,}자, {status})"
        )
        self.status_log.appendPlainText(
            f"자막 {estimate.segment_count}개를 불러와 Gemini 예상량을 계산했습니다: "
            f"{estimate.estimated_chars:,}자"
        )

        if estimate.source_preview:
            self.preview.setPlainText(estimate.source_preview)

    def _find_next_preview_match(self) -> None:
        query = self.preview_search_input.text().strip()
        if not query:
            return
        if self.preview.find(query):
            return

        cursor = self.preview.textCursor()
        cursor.movePosition(QTextCursor.Start)
        self.preview.setTextCursor(cursor)
        if not self.preview.find(query):
            self.status_log.appendPlainText(f"미리보기에서 찾지 못했습니다: {query}")

    def _open_preview_in_notepad(self) -> None:
        content = self.preview.toPlainText().strip()
        if not content:
            self.status_log.appendPlainText("메모장으로 열 미리보기 내용이 없습니다.")
            return

        path = get_user_data_dir() / "preview-current.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content + "\n", encoding="utf-8")
        subprocess.Popen(["notepad.exe", str(path)])
        self.status_log.appendPlainText(f"미리보기를 메모장으로 열었습니다: {path}")

    def _on_gemini_estimate_failed(self, message: str) -> None:
        self._refresh_gemini_usage_label()
        self.status_log.appendPlainText(f"Gemini 예상량 계산 실패: {message}")

    def _run_pipeline(self) -> None:
        try:
            request = self._build_request()
        except SubtitleAlignerError as exc:
            self.status_log.appendPlainText(str(exc))
            return
        self._start_pipeline(request, "자막 처리 및 export 실행 중...")

    def _run_source_only_pipeline(self) -> None:
        try:
            request = self._build_request(force_source_only=True)
        except SubtitleAlignerError as exc:
            self.status_log.appendPlainText(str(exc))
            return
        self.status_log.appendPlainText("빠른 원문 저장 모드로 실행합니다.")
        self._start_pipeline(request, "원문 자막 export 실행 중...")

    def _start_pipeline(self, request: ProcessRequest, start_message: str) -> None:
        self.cancel_event.clear()
        self._set_running_state(True)
        self._on_progress(0, "작업 시작")
        self.status_log.appendPlainText(start_message)

        worker: Worker | None = None

        def emit_progress(percent: int, message: str) -> None:
            if worker is not None:
                worker.signals.progress.emit(percent, message)

        worker = Worker(
            self.pipeline.process,
            request,
            progress_callback=emit_progress,
            should_cancel=self.cancel_event.is_set,
        )
        worker.signals.finished.connect(self._on_process_finished)
        worker.signals.failed.connect(self._on_worker_failed)
        worker.signals.progress.connect(self._on_progress)
        self.thread_pool.start(worker)

    def _build_request(self, force_source_only: bool = False) -> ProcessRequest:
        output_dir_text = self.output_dir_input.text().strip()
        if not output_dir_text:
            raise ValidationError("출력 폴더를 선택해주세요.")

        save_output_dir(output_dir_text)
        self._save_gemini_api_key()

        selected_track_id = self.track_selector.currentData()
        if isinstance(selected_track_id, str) and not selected_track_id:
            selected_track_id = None

        return ProcessRequest(
            youtube_url=self.url_input.text().strip(),
            selected_track_id=selected_track_id if isinstance(selected_track_id, str) else None,
            output_mode=self.output_mode.currentData(),
            translation_mode="source_only" if force_source_only else self.translation_mode.currentData(),
            export_format=self.export_format.currentText(),
            output_dir=Path(output_dir_text),
            time_range=TimeRange(
                start_sec=self._parse_time_or_none(self.start_time.text().strip()),
                end_sec=self._parse_time_or_none(self.end_time.text().strip()),
            ),
            translation_provider=self.translation_provider.currentData(),
            target_language=self.settings.translation.target_language,
            translation_api_key=self.gemini_api_key.text().strip(),
            gemini_daily_char_budget=self.settings.translation.gemini_daily_char_budget,
            gemini_batch_char_limit=self.settings.translation.gemini_batch_char_limit,
            source_reference_text=self.reference_text.toPlainText().strip(),
        )

    def _on_process_finished(self, result) -> None:
        self._set_running_state(False)
        self._on_progress(100, "작업 완료")
        self.status_log.appendPlainText(f"완료: {result.output_path}")
        self.status_log.appendPlainText(f"트랙: {result.track.display_name}")
        self._refresh_gemini_usage_label()

        preview_items = self.pipeline.preview_items(result.segments, limit=8)
        preview_lines: list[str] = []
        for item in preview_items:
            preview_lines.append(item.time_range)
            preview_lines.append(f"source: {item.source_text}")
            if item.ko_text:
                preview_lines.append(f"ko: {item.ko_text}")
            preview_lines.append("")
        self.preview.setPlainText("\n".join(preview_lines).strip())

    def _on_worker_failed(self, message: str) -> None:
        self._set_running_state(False)
        self._refresh_gemini_usage_label()
        if "중단" in message:
            self.progress_bar.setValue(0)
            self.progress_bar.setFormat("중단됨")
            self.progress_status.setText("중단됨")
        self.status_log.appendPlainText(f"오류: {message}")

    def _on_progress(self, percent: int, message: str) -> None:
        self.progress_bar.setValue(percent)
        self.progress_bar.setFormat(f"{percent}%")
        self.progress_status.setText(message or "진행 중")
        if message:
            self.status_log.appendPlainText(f"[{percent}%] {message}")

    def _cancel_work(self) -> None:
        if not self.cancel_button.isEnabled():
            return
        self.cancel_event.set()
        self.cancel_button.setEnabled(False)
        self.status_log.appendPlainText("중단 요청을 보냈습니다. 현재 단계가 끝나는 즉시 멈춥니다.")

    @staticmethod
    def _parse_time_or_none(value: str) -> float | None:
        if not value:
            return None

        parts = value.split(":")
        try:
            if len(parts) == 1:
                return float(parts[0])
            if len(parts) == 2:
                minutes, seconds = parts
                return int(minutes) * 60 + float(seconds)
            if len(parts) == 3:
                hours, minutes, seconds = parts
                return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
        except ValueError as exc:
            raise ValidationError(f"잘못된 시간 형식입니다: {value}") from exc

        raise ValidationError(f"잘못된 시간 형식입니다: {value}")

    def _set_running_state(self, is_running: bool) -> None:
        self.run_button.setEnabled(not is_running)
        self.source_only_button.setEnabled(not is_running)
        self.cancel_button.setEnabled(is_running)
        self.track_load_button.setEnabled(not is_running)

    @staticmethod
    def _set_combo_by_data(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)
