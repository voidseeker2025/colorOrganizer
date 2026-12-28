from __future__ import annotations

import sys
from pathlib import Path

import pytest

if sys.platform != "win32":
    pytest.skip("Requires an interactive Windows desktop", allow_module_level=True)

from desktop_color_organizer.layout.snapshot import SNAPSHOT_VERSION, load_snapshot, save_snapshot
from desktop_color_organizer.layout.windows.shell_view import capture_desktop_snapshot

pytestmark = [pytest.mark.integration, pytest.mark.windows]


def test_capture_and_persist_real_desktop_snapshot_without_moving_items(
    tmp_path: Path,
) -> None:
    snapshot = capture_desktop_snapshot()
    positions_before = {item.pidl: item.position for item in snapshot.items}

    path = save_snapshot(snapshot, tmp_path / "desktop-layout.json")
    restored = load_snapshot(path)
    positions_after = {item.pidl: item.position for item in capture_desktop_snapshot().items}

    assert restored == snapshot
    assert snapshot.version == SNAPSHOT_VERSION
    assert snapshot.created_at.tzinfo is not None
    assert snapshot.icon_spacing.x > 0
    assert snapshot.icon_spacing.y > 0
    assert snapshot.display.monitors
    assert all(item.name for item in snapshot.items)
    assert all(item.parsing_path for item in snapshot.items)
    assert all(item.pidl for item in snapshot.items)
    assert positions_after == positions_before
    assert list(tmp_path.glob(f".{path.name}.*.tmp")) == []
