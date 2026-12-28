from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from desktop_color_organizer.layout.models import (
    DesktopShellItem,
    DisplayTopology,
    LayoutSnapshot,
    MonitorInfo,
    Point,
    Rect,
)
from desktop_color_organizer.layout.snapshot import (
    SNAPSHOT_VERSION,
    SnapshotError,
    load_snapshot,
    save_snapshot,
)


def make_snapshot() -> LayoutSnapshot:
    return LayoutSnapshot(
        version=SNAPSHOT_VERSION,
        created_at=datetime(2026, 12, 29, 8, 30, tzinfo=UTC),
        items=(
            DesktopShellItem(
                name="微信",
                parsing_path=r"C:\Users\测试\Desktop\微信.lnk",
                pidl=b"\x00\xff\x80binary\x00",
                position=Point(x=-1920, y=120),
                is_shortcut=True,
            ),
            DesktopShellItem(
                name="回收站",
                parsing_path="::{645FF040-5081-101B-9F08-00AA002F954E}",
                pidl=b"\x14\x00\x00\x00",
                position=Point(x=28, y=2),
                is_shortcut=False,
            ),
        ),
        folder_flags=0x40200224,
        icon_spacing=Point(x=152, y=204),
        display=DisplayTopology(
            virtual_screen=Rect(left=-1920, top=-200, right=3520, bottom=1080),
            monitors=(
                MonitorInfo(
                    device_name=r"\\.\DISPLAY2",
                    bounds=Rect(left=-1920, top=-200, right=0, bottom=880),
                    work_area=Rect(left=-1920, top=-200, right=0, bottom=832),
                    is_primary=False,
                    dpi=120,
                ),
                MonitorInfo(
                    device_name=r"\\.\DISPLAY1",
                    bounds=Rect(left=0, top=0, right=3520, bottom=1080),
                    work_area=Rect(left=0, top=0, right=3520, bottom=1032),
                    is_primary=True,
                    dpi=None,
                ),
            ),
        ),
    )


def test_snapshot_round_trip_preserves_unicode_binary_and_negative_coordinates(
    tmp_path: Path,
) -> None:
    path = tmp_path / "state" / "desktop.json"
    snapshot = make_snapshot()

    assert save_snapshot(snapshot, path) == path
    assert load_snapshot(path) == snapshot
    assert "微信" in path.read_text(encoding="utf-8")
    assert list(path.parent.glob(f".{path.name}.*.tmp")) == []


def test_failed_atomic_replace_preserves_existing_snapshot_and_removes_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "desktop.json"
    path.write_text("original", encoding="utf-8")

    def fail_replace(source: str | os.PathLike[str], destination: str | os.PathLike[str]) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", fail_replace)

    with pytest.raises(OSError, match="replace failed"):
        save_snapshot(make_snapshot(), path)

    assert path.read_text(encoding="utf-8") == "original"
    assert list(tmp_path.glob(f".{path.name}.*.tmp")) == []


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ("{not json", "Cannot read layout snapshot"),
        (json.dumps({"version": SNAPSHOT_VERSION + 1}), "Invalid layout snapshot"),
        (json.dumps([]), "Invalid layout snapshot"),
    ],
)
def test_invalid_snapshot_is_rejected(tmp_path: Path, payload: str, message: str) -> None:
    path = tmp_path / "desktop.json"
    path.write_text(payload, encoding="utf-8")

    with pytest.raises(SnapshotError, match=message):
        load_snapshot(path)


def test_snapshot_without_timezone_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "desktop.json"
    save_snapshot(make_snapshot(), path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["created_at"] = "2026-12-29T08:30:00"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SnapshotError, match="Invalid layout snapshot"):
        load_snapshot(path)


def test_snapshot_with_invalid_binary_pidls_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "desktop.json"
    save_snapshot(make_snapshot(), path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["items"][0]["pidl"] = "not base64!"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SnapshotError, match="Invalid layout snapshot"):
        load_snapshot(path)
