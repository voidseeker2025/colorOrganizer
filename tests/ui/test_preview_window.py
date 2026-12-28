from __future__ import annotations

import pytest
from PIL import Image
from pytestqt.qtbot import QtBot

from desktop_color_organizer.color_analyzer import ColorAnalyzer
from desktop_color_organizer.desktop_scanner import DesktopItem
from desktop_color_organizer.preview_window import PreviewEntry, PreviewWindow

pytestmark = pytest.mark.ui


def make_item(name: str = "Example") -> DesktopItem:
    return DesktopItem(
        name=name,
        target_path=r"C:\Apps\example.exe",
        icon_path=r"C:\Apps\example.exe",
        lnk_path=rf"C:\Users\Public\Desktop\{name}.lnk",
    )


def make_colored_entry(
    name: str = "Example", rgb: tuple[int, int, int] = (255, 0, 0)
) -> PreviewEntry:
    image = Image.new("RGBA", (32, 32), (*rgb, 255))
    profile = ColorAnalyzer().analyze(image)
    assert profile is not None
    return PreviewEntry(item=make_item(name), image=image, profile=profile)


def wait_for_scan(qtbot: QtBot, window: PreviewWindow) -> None:
    qtbot.waitUntil(lambda: window.scan_button.isEnabled(), timeout=5000)


def test_window_displays_icon_color_details_and_palette(qtbot: QtBot) -> None:
    window = PreviewWindow(entry_loader=lambda: [make_colored_entry()])
    qtbot.addWidget(window)
    window.show()

    window.start_scan()
    qtbot.waitUntil(lambda: len(window.cards) == 1, timeout=5000)
    wait_for_scan(qtbot, window)

    card = window.cards[0]
    assert card.name_label.text() == "Example"
    assert "#FF0000" in card.color_label.text()
    assert "Chromatic" in card.color_label.text()
    assert "Lab" in card.details_label.text()
    assert card.icon_label.pixmap() is not None
    assert not card.icon_label.pixmap().isNull()
    assert len(card.palette_swatches) == 1
    assert "1 shortcuts" in window.summary_label.text()
    assert "1 color profiles" in window.summary_label.text()
    assert "0 unclassified" in window.summary_label.text()
    assert len(window.group_headers) == 1
    assert "Red" in window.group_headers[0].text()


def test_window_displays_unclassified_entry(qtbot: QtBot) -> None:
    entry = PreviewEntry(item=make_item("Empty"), image=None, profile=None)
    window = PreviewWindow(entry_loader=lambda: [entry])
    qtbot.addWidget(window)

    window.start_scan()
    qtbot.waitUntil(lambda: len(window.cards) == 1, timeout=5000)
    wait_for_scan(qtbot, window)

    assert window.cards[0].color_label.text() == "Color unavailable"
    assert "1 unclassified" in window.summary_label.text()


def test_window_orders_color_groups_and_places_unclassified_last(qtbot: QtBot) -> None:
    entries = [
        make_colored_entry("Blue", (0, 0, 255)),
        PreviewEntry(item=make_item("Empty"), image=None, profile=None),
        make_colored_entry("Red", (255, 0, 0)),
    ]
    window = PreviewWindow(entry_loader=lambda: entries)
    qtbot.addWidget(window)

    window.start_scan()
    qtbot.waitUntil(lambda: len(window.cards) == 3, timeout=5000)
    wait_for_scan(qtbot, window)

    assert [card.name_label.text() for card in window.cards] == ["Red", "Blue", "Empty"]
    assert len(window.group_headers) == 3
    assert "Red" in window.group_headers[0].text()
    assert "Blue" in window.group_headers[1].text()
    assert "Unclassified" in window.group_headers[2].text()


def test_loader_failure_is_shown_and_scan_can_be_retried(qtbot: QtBot) -> None:
    attempts = 0

    def load_entries() -> list[PreviewEntry]:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("scanner unavailable")
        return [make_colored_entry()]

    window = PreviewWindow(entry_loader=load_entries)
    qtbot.addWidget(window)

    window.start_scan()
    qtbot.waitUntil(lambda: "scanner unavailable" in window.summary_label.text(), timeout=5000)
    wait_for_scan(qtbot, window)
    assert window.cards == ()

    window.start_scan()
    qtbot.waitUntil(lambda: len(window.cards) == 1, timeout=5000)
    wait_for_scan(qtbot, window)
    assert attempts == 2


def test_rescan_replaces_existing_cards(qtbot: QtBot) -> None:
    window = PreviewWindow(entry_loader=lambda: [make_colored_entry()])
    qtbot.addWidget(window)

    for _ in range(2):
        window.start_scan()
        qtbot.waitUntil(lambda: len(window.cards) == 1, timeout=5000)
        wait_for_scan(qtbot, window)

    assert len(window.cards) == 1
    assert window.scan_button.isEnabled()
