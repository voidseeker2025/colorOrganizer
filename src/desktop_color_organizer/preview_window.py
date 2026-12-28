"""A visual preview of the current scanning, icon, and color-analysis pipeline."""

# ruff: noqa: RUF001

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from PIL import Image
from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtGui import QCloseEvent, QImage, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from desktop_color_organizer.color_analyzer import ColorAnalyzer, ColorProfile
from desktop_color_organizer.desktop_scanner import DesktopItem, scan_desktops
from desktop_color_organizer.grouping import ColorGroupingEngine, GroupingItem
from desktop_color_organizer.icon_extractor import IconExtractor

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PreviewEntry:
    item: DesktopItem
    image: Image.Image | None
    profile: ColorProfile | None
    error: str | None = None


def load_preview_entries() -> list[PreviewEntry]:
    extractor = IconExtractor(size=(64, 64))
    analyzer = ColorAnalyzer()
    entries: list[PreviewEntry] = []
    for item in scan_desktops():
        try:
            image = extractor.extract(item)
            profile = analyzer.analyze(image) if image is not None else None
            entries.append(PreviewEntry(item=item, image=image, profile=profile))
        except Exception as exc:
            logger.exception("无法生成预览：%s", item.lnk_path)
            entries.append(PreviewEntry(item=item, image=None, profile=None, error=str(exc)))
    return entries


class PreviewWorker(QObject):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, loader: Callable[[], list[PreviewEntry]]) -> None:
        super().__init__()
        self._loader = loader

    @Slot()
    def run(self) -> None:
        try:
            entries = self._loader()
        except Exception as exc:
            logger.exception("桌面预览扫描失败")
            self.failed.emit(str(exc))
            return
        self.succeeded.emit(entries)


def pillow_to_pixmap(image: Image.Image) -> QPixmap:
    rgba = image.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimage = QImage(
        data,
        rgba.width,
        rgba.height,
        rgba.width * 4,
        QImage.Format.Format_RGBA8888,
    )
    return QPixmap.fromImage(qimage.copy())


class IconPreviewCard(QFrame):
    def __init__(self, entry: PreviewEntry) -> None:
        super().__init__()
        self.setObjectName("iconPreviewCard")
        self.entry = entry
        self.palette_swatches: list[QLabel] = []

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(16)

        self.icon_label = QLabel()
        self.icon_label.setObjectName("iconLabel")
        self.icon_label.setFixedSize(72, 72)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if entry.image is not None:
            pixmap = pillow_to_pixmap(entry.image)
            self.icon_label.setPixmap(
                pixmap.scaled(
                    64,
                    64,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        else:
            self.icon_label.setText("No icon")
            self.icon_label.setStyleSheet("color: #8b98ab; border: 1px dashed #465168;")
        layout.addWidget(self.icon_label)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(4)
        self.name_label = QLabel(entry.item.name)
        self.name_label.setObjectName("nameLabel")
        self.name_label.setStyleSheet("font-size: 15px; font-weight: 600;")
        text_layout.addWidget(self.name_label)

        self.color_label = QLabel()
        self.color_label.setObjectName("colorLabel")
        self.details_label = QLabel()
        self.details_label.setObjectName("detailsLabel")
        self.details_label.setStyleSheet("color: #9eabc0;")
        if entry.profile is not None:
            profile = entry.profile
            category = "Neutral" if profile.is_neutral else "Chromatic"
            self.color_label.setText(
                f"{profile.dominant_hex}  ·  RGB {profile.dominant_rgb}  ·  {category}"
            )
            lab = ", ".join(f"{value:.2f}" for value in profile.dominant_lab)
            self.details_label.setText(
                f"Lab ({lab})  ·  {profile.valid_pixel_count:,} visible pixels"
            )
        else:
            message = entry.error or "Color unavailable"
            self.color_label.setText(message)
            self.color_label.setStyleSheet("color: #e69f8d;")
            self.details_label.setText("This item will remain unclassified.")
        text_layout.addWidget(self.color_label)
        text_layout.addWidget(self.details_label)

        self.path_label = QLabel(entry.item.lnk_path)
        self.path_label.setObjectName("pathLabel")
        self.path_label.setStyleSheet("color: #78879c; font-size: 11px;")
        self.path_label.setToolTip(entry.item.lnk_path)
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text_layout.addWidget(self.path_label)
        layout.addLayout(text_layout, stretch=1)

        palette_layout = QVBoxLayout()
        palette_label = QLabel("Palette")
        palette_label.setStyleSheet("color: #9eabc0; font-size: 11px;")
        palette_layout.addWidget(palette_label)
        swatch_layout = QHBoxLayout()
        swatch_layout.setSpacing(5)
        if entry.profile is not None:
            for color in entry.profile.palette:
                swatch = QLabel()
                swatch.setFixedSize(28, 28)
                swatch.setStyleSheet(
                    f"background-color: {color.hex_color}; "
                    "border: 1px solid #465168; border-radius: 5px;"
                )
                swatch.setToolTip(f"{color.hex_color} · {color.coverage:.1%}")
                self.palette_swatches.append(swatch)
                swatch_layout.addWidget(swatch)
        else:
            swatch_layout.addWidget(QLabel("—"))
        swatch_layout.addStretch()
        palette_layout.addLayout(swatch_layout)
        palette_layout.addStretch()
        layout.addLayout(palette_layout)


class PreviewWindow(QMainWindow):
    def __init__(self, entry_loader: Callable[[], list[PreviewEntry]] | None = None) -> None:
        super().__init__()
        self._entry_loader = entry_loader or load_preview_entries
        self._thread: QThread | None = None
        self._worker: PreviewWorker | None = None
        self._cards: list[IconPreviewCard] = []
        self._group_headers: list[QLabel] = []

        self.setWindowTitle("DesktopColorOrganizer · Preview")
        self.resize(1100, 720)
        self.setMinimumSize(760, 480)

        central = QWidget()
        self.setCentralWidget(central)
        outer_layout = QVBoxLayout(central)
        outer_layout.setContentsMargins(22, 18, 22, 18)
        outer_layout.setSpacing(14)

        header_layout = QHBoxLayout()
        title_layout = QVBoxLayout()
        title = QLabel("Desktop Color Organizer")
        title.setStyleSheet("font-size: 23px; font-weight: 650;")
        subtitle = QLabel("Shortcuts → Icons → Dominant colors → Groups")
        subtitle.setStyleSheet("color: #8b98ab;")
        title_layout.addWidget(title)
        title_layout.addWidget(subtitle)
        header_layout.addLayout(title_layout)
        header_layout.addStretch()

        self.scan_button = QPushButton("Scan desktop")
        self.scan_button.setObjectName("scanButton")
        self.scan_button.setMinimumSize(130, 38)
        self.scan_button.clicked.connect(self.start_scan)
        header_layout.addWidget(self.scan_button)
        outer_layout.addLayout(header_layout)

        self.summary_label = QLabel("Ready to scan the current Windows desktop.")
        self.summary_label.setObjectName("summaryLabel")
        self.summary_label.setStyleSheet("color: #9eabc0;")
        outer_layout.addWidget(self.summary_label)

        self.scroll_area = QScrollArea()
        self.scroll_area.setObjectName("previewScrollArea")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.viewport().setStyleSheet("background-color: #11161f;")
        self.scroll_content = QWidget()
        self.scroll_content.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.cards_layout = QVBoxLayout(self.scroll_content)
        self.cards_layout.setContentsMargins(0, 0, 6, 0)
        self.cards_layout.setSpacing(10)
        self.scroll_area.setWidget(self.scroll_content)
        outer_layout.addWidget(self.scroll_area, stretch=1)

        self.setStyleSheet(
            """
            QMainWindow, QWidget#centralWidget, QWidget#scrollContent {
                background-color: #11161f;
            }
            QWidget { color: #e7edf5; font-family: "Segoe UI"; font-size: 13px; }
            QFrame#iconPreviewCard {
                background-color: #1b2330;
                border: 1px solid #2d3849;
                border-radius: 9px;
            }
            QPushButton {
                background-color: #3478d4;
                border: none;
                border-radius: 6px;
                color: white;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #4289e5; }
            QPushButton:disabled { background-color: #354255; color: #8290a3; }
            QScrollArea { background-color: #11161f; }
            QScrollBar:vertical { background: #11161f; width: 12px; }
            QScrollBar::handle:vertical {
                background: #3b485b; border-radius: 5px; min-height: 30px;
            }
            """
        )
        central.setObjectName("centralWidget")
        self.scroll_content.setObjectName("scrollContent")

    @property
    def cards(self) -> tuple[IconPreviewCard, ...]:
        return tuple(self._cards)

    @property
    def group_headers(self) -> tuple[QLabel, ...]:
        return tuple(self._group_headers)

    @Slot()
    def start_scan(self) -> None:
        if self._thread is not None:
            return

        self._clear_cards()
        self.scan_button.setEnabled(False)
        self.summary_label.setText("Scanning shortcuts, extracting icons, and analyzing colors…")

        thread = QThread(self)
        worker = PreviewWorker(self._entry_loader)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.succeeded.connect(self._show_entries)
        worker.failed.connect(self._show_error)
        worker.succeeded.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.succeeded.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(self._scan_finished)
        thread.finished.connect(thread.deleteLater)
        self._thread = thread
        self._worker = worker
        thread.start()

    @Slot(object)
    def _show_entries(self, value: object) -> None:
        entries = (
            [entry for entry in value if isinstance(entry, PreviewEntry)]
            if isinstance(value, list)
            else []
        )
        self._clear_cards()
        grouping_items = [
            GroupingItem(
                key=entry.item.lnk_path,
                name=entry.item.name,
                profile=entry.profile,
            )
            for entry in entries
        ]
        result = ColorGroupingEngine().group(grouping_items)
        entries_by_key = {entry.item.lnk_path: entry for entry in entries}

        for group in result.groups:
            self._add_group_header(
                f"{group.label}  ·  {group.representative_hex}  ·  {len(group.members)} items",
                group.representative_hex,
            )
            for member in group.members:
                self._add_card(entries_by_key[member.key])

        if result.unclassified:
            self._add_group_header(f"Unclassified  ·  {len(result.unclassified)} items")
            for item in result.unclassified:
                self._add_card(entries_by_key[item.key])
        self.cards_layout.addStretch()

        analyzed = sum(entry.profile is not None for entry in entries)
        neutral = sum(entry.profile is not None and entry.profile.is_neutral for entry in entries)
        self.summary_label.setText(
            f"{len(self._cards)} shortcuts  ·  {analyzed} color profiles  ·  "
            f"{len(result.groups)} groups  ·  {neutral} neutral  ·  "
            f"{len(self._cards) - analyzed} unclassified"
        )
        if not self._cards:
            empty = QLabel("No desktop shortcuts were found.")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.cards_layout.addWidget(empty)

    def _add_card(self, entry: PreviewEntry) -> None:
        card = IconPreviewCard(entry)
        self._cards.append(card)
        self.cards_layout.addWidget(card)

    def _add_group_header(self, text: str, color: str | None = None) -> None:
        header = QLabel()
        header.setObjectName("groupHeader")
        marker = (
            f"<span style='color: {color}; font-size: 20px;'>●</span> " if color is not None else ""
        )
        header.setText(f"{marker}<b>{text}</b>")
        header.setStyleSheet(
            "background-color: #11161f; color: #b9c5d5; padding: 12px 4px 2px 4px;"
        )
        self._group_headers.append(header)
        self.cards_layout.addWidget(header)

    @Slot(str)
    def _show_error(self, message: str) -> None:
        self.summary_label.setText(f"Scan failed: {message}")

    @Slot()
    def _scan_finished(self) -> None:
        self._thread = None
        self._worker = None
        self.scan_button.setEnabled(True)

    def _clear_cards(self) -> None:
        self._cards.clear()
        self._group_headers.clear()
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            if item is None:
                continue
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.quit()
            self._thread.wait()
        event.accept()
