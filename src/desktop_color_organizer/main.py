"""Launch the DesktopColorOrganizer visual preview."""

from __future__ import annotations

import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from desktop_color_organizer.preview_window import PreviewWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("DesktopColorOrganizer")
    app.setApplicationDisplayName("Desktop Color Organizer")
    app.setStyle("Fusion")

    window = PreviewWindow()
    window.show()
    QTimer.singleShot(0, window.start_scan)
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
