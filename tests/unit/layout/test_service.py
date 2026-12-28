from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from desktop_color_organizer.layout.models import (
    DesktopShellItem,
    DisplayTopology,
    ItemPosition,
    LayoutSnapshot,
    Point,
    Rect,
)
from desktop_color_organizer.layout.service import LayoutService
from desktop_color_organizer.layout.snapshot import load_snapshot

_DISPLAY = DisplayTopology(
    virtual_screen=Rect(left=0, top=0, right=1600, bottom=1000),
    monitors=(),
)
_ORIGIN = Point(x=0, y=0)


class FakeAdapter:
    def __init__(
        self,
        *captures: LayoutSnapshot,
        position_errors: set[int] | None = None,
        flag_errors: set[int] | None = None,
    ) -> None:
        self.captures = list(captures)
        self.position_errors = position_errors or set()
        self.flag_errors = flag_errors or set()
        self.position_calls: list[tuple[ItemPosition, ...]] = []
        self.flag_calls: list[tuple[int, int]] = []

    def capture(self) -> LayoutSnapshot:
        assert self.captures, "Unexpected desktop capture"
        return self.captures.pop(0)

    def set_positions(self, positions: tuple[ItemPosition, ...]) -> None:
        self.position_calls.append(positions)
        if len(self.position_calls) in self.position_errors:
            raise RuntimeError("position call failed")

    def set_view_flags(self, mask: int, flags: int) -> None:
        self.flag_calls.append((mask, flags))
        if len(self.flag_calls) in self.flag_errors:
            raise RuntimeError("flag call failed")


def make_item(
    name: str = "A",
    *,
    pidl: bytes | None = None,
    path: str | None = None,
    position: Point = _ORIGIN,
) -> DesktopShellItem:
    return DesktopShellItem(
        name=name,
        parsing_path=path or rf"C:\Users\Public\Desktop\{name}.lnk",
        pidl=pidl or name.encode("utf-8"),
        position=position,
        is_shortcut=True,
    )


def make_snapshot(
    *items: DesktopShellItem,
    flags: int = 0,
    display: DisplayTopology = _DISPLAY,
) -> LayoutSnapshot:
    return LayoutSnapshot(
        version=1,
        created_at=datetime(2026, 12, 29, tzinfo=UTC),
        items=items,
        folder_flags=flags,
        icon_spacing=Point(x=100, y=100),
        display=display,
    )


def test_successful_restore_saves_recovery_snapshot_positions_then_restores_flags(
    tmp_path: Path,
) -> None:
    saved_item = make_item(position=Point(x=100, y=200))
    current_item = make_item(position=Point(x=0, y=0))
    saved = make_snapshot(saved_item, flags=0x1)
    before = make_snapshot(current_item, flags=0x4)
    after = make_snapshot(saved_item, flags=0x1)
    adapter = FakeAdapter(before, after)
    recovery_path = tmp_path / "before-restore.json"

    result = LayoutService(adapter).restore(saved, recovery_path)

    assert result.success
    assert result.restored == (saved_item,)
    assert adapter.position_calls == [
        (ItemPosition(pidl=current_item.pidl, position=saved_item.position),)
    ]
    assert adapter.flag_calls == [(0x5, 0x1)]
    assert load_snapshot(recovery_path) == before
    assert not result.rollback_attempted
    assert adapter.captures == []


def test_changed_pidl_falls_back_to_normalized_path(tmp_path: Path) -> None:
    saved_item = make_item(
        pidl=b"old-pidl",
        path="C:/USERS/PUBLIC/Desktop/./A.lnk",
        position=Point(x=100, y=0),
    )
    current_item = make_item(pidl=b"new-pidl")
    adapter = FakeAdapter(
        make_snapshot(current_item),
        make_snapshot(make_item(pidl=b"new-pidl", position=saved_item.position)),
    )

    result = LayoutService(adapter).restore(make_snapshot(saved_item), tmp_path / "recovery.json")

    assert result.success
    assert adapter.position_calls[0][0].pidl == b"new-pidl"


def test_matching_pidl_takes_priority_over_a_renamed_path(tmp_path: Path) -> None:
    saved_item = make_item(path=r"C:\Old\A.lnk", position=Point(x=100, y=0))
    current_item = make_item(path=r"C:\Renamed\A.lnk")
    adapter = FakeAdapter(
        make_snapshot(current_item),
        make_snapshot(make_item(path=current_item.parsing_path, position=saved_item.position)),
    )

    result = LayoutService(adapter).restore(make_snapshot(saved_item), tmp_path / "recovery.json")

    assert result.success
    assert result.missing == ()
    assert result.ambiguous == ()


def test_missing_and_ambiguous_items_are_reported_without_writes(tmp_path: Path) -> None:
    missing = make_item("Missing")
    ambiguous = make_item("Ambiguous", pidl=b"unknown")
    duplicates = (
        make_item("First", path=ambiguous.parsing_path, pidl=b"first"),
        make_item("Second", path=ambiguous.parsing_path, pidl=b"second"),
    )
    adapter = FakeAdapter(make_snapshot(*duplicates))
    recovery_path = tmp_path / "recovery.json"

    result = LayoutService(adapter).restore(make_snapshot(missing, ambiguous), recovery_path)

    assert result.success
    assert result.missing == (missing,)
    assert result.ambiguous == (ambiguous,)
    assert not recovery_path.exists()
    assert adapter.position_calls == []
    assert adapter.flag_calls == []


def test_display_topology_change_cancels_restore_before_snapshot_or_writes(
    tmp_path: Path,
) -> None:
    changed_display = DisplayTopology(
        virtual_screen=Rect(left=-1920, top=0, right=1600, bottom=1080),
        monitors=(),
    )
    adapter = FakeAdapter(make_snapshot(make_item(), display=changed_display))
    recovery_path = tmp_path / "recovery.json"

    result = LayoutService(adapter).restore(
        make_snapshot(make_item(position=Point(x=100, y=0))), recovery_path
    )

    assert not result.success
    assert "Display topology has changed" in str(result.error)
    assert not result.rollback_attempted
    assert not recovery_path.exists()
    assert adapter.position_calls == []


def test_recovery_snapshot_failure_prevents_all_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter = FakeAdapter(make_snapshot(make_item()))

    def fail_save(_snapshot: LayoutSnapshot, _path: Path | str) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr("desktop_color_organizer.layout.service.save_snapshot", fail_save)

    result = LayoutService(adapter).restore(
        make_snapshot(make_item(position=Point(x=100, y=0))),
        tmp_path / "recovery.json",
    )

    assert not result.success
    assert "disk full" in str(result.error)
    assert not result.rollback_attempted
    assert adapter.position_calls == []
    assert adapter.flag_calls == []


def test_position_failure_rolls_back_every_pre_restore_item(tmp_path: Path) -> None:
    current_item = make_item()
    extra_item = make_item("Extra", position=Point(x=300, y=400))
    before = make_snapshot(current_item, extra_item)
    adapter = FakeAdapter(before, before, position_errors={1})

    result = LayoutService(adapter).restore(
        make_snapshot(make_item(position=Point(x=100, y=0))),
        tmp_path / "recovery.json",
    )

    assert not result.success
    assert result.rollback_attempted
    assert result.rollback_succeeded
    assert len(adapter.position_calls) == 2
    assert adapter.position_calls[1] == (
        ItemPosition(pidl=current_item.pidl, position=current_item.position),
        ItemPosition(pidl=extra_item.pidl, position=extra_item.position),
    )


def test_read_back_mismatch_triggers_verified_rollback(tmp_path: Path) -> None:
    saved_item = make_item(position=Point(x=100, y=0))
    before = make_snapshot(make_item())
    wrong_after = make_snapshot(make_item(position=Point(x=75, y=0)))
    adapter = FakeAdapter(before, wrong_after, before)

    result = LayoutService(adapter).restore(make_snapshot(saved_item), tmp_path / "recovery.json")

    assert not result.success
    assert len(result.mismatches) == 1
    assert result.mismatches[0].actual == Point(x=75, y=0)
    assert result.rollback_succeeded
    assert len(adapter.position_calls) == 2


def test_failed_rollback_is_reported(tmp_path: Path) -> None:
    before = make_snapshot(make_item())
    adapter = FakeAdapter(before, position_errors={1, 2})

    result = LayoutService(adapter).restore(
        make_snapshot(make_item(position=Point(x=100, y=0))),
        tmp_path / "recovery.json",
    )

    assert not result.success
    assert result.rollback_attempted
    assert result.rollback_succeeded is False
    assert "position call failed" in str(result.rollback_error)


def test_flag_verification_failure_restores_original_positions_and_flags(
    tmp_path: Path,
) -> None:
    saved_item = make_item(position=Point(x=100, y=0))
    before = make_snapshot(make_item(), flags=0x4)
    wrong_after = make_snapshot(saved_item, flags=0x4)
    adapter = FakeAdapter(before, wrong_after, before)

    result = LayoutService(adapter).restore(
        make_snapshot(saved_item, flags=0x1), tmp_path / "recovery.json"
    )

    assert not result.success
    assert "view flags did not verify" in str(result.error)
    assert adapter.flag_calls == [(0x5, 0x1), (0x5, 0x4)]
    assert result.rollback_succeeded


def test_position_tolerance_accepts_small_shell_rounding_difference(tmp_path: Path) -> None:
    saved_item = make_item(position=Point(x=100, y=100))
    adapter = FakeAdapter(
        make_snapshot(make_item()),
        make_snapshot(make_item(position=Point(x=102, y=98))),
    )

    result = LayoutService(adapter, position_tolerance=2).restore(
        make_snapshot(saved_item), tmp_path / "recovery.json"
    )

    assert result.success
    assert not result.rollback_attempted


def test_already_matching_layout_is_a_no_op(tmp_path: Path) -> None:
    item = make_item(position=Point(x=100, y=100))
    adapter = FakeAdapter(make_snapshot(item, flags=0x5))
    recovery_path = tmp_path / "recovery.json"

    result = LayoutService(adapter).restore(make_snapshot(item, flags=0x5), recovery_path)

    assert result.success
    assert result.restored == (item,)
    assert not recovery_path.exists()
    assert adapter.position_calls == []
    assert adapter.flag_calls == []


def test_initial_capture_failure_is_returned_without_rollback(tmp_path: Path) -> None:
    adapter = FakeAdapter()

    result = LayoutService(adapter).restore(make_snapshot(), tmp_path / "recovery.json")

    assert not result.success
    assert "Cannot capture" in str(result.error)
    assert not result.rollback_attempted


def test_negative_position_tolerance_is_rejected() -> None:
    with pytest.raises(ValueError, match="tolerance"):
        LayoutService(FakeAdapter(), position_tolerance=-1)
