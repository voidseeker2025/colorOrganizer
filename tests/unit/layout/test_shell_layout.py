from __future__ import annotations

import ctypes
import sys
from types import SimpleNamespace
from typing import Any

import pytest

if sys.platform != "win32":
    pytest.skip("Requires Windows Shell APIs", allow_module_level=True)

from desktop_color_organizer.layout.models import ItemPosition, Point
from desktop_color_organizer.layout.windows import shell_layout
from desktop_color_organizer.layout.windows.shell_layout import (
    ShellLayoutError,
    WindowsDesktopLayoutAdapter,
)


def test_native_position_call_copies_pidls_and_uses_position_only_flag() -> None:
    calls: list[tuple[int, Any, Any, int]] = []
    view = SimpleNamespace(
        SelectAndPositionItems=lambda count, pidls, points, flags: calls.append(
            (count, pidls, points, flags)
        )
    )
    positions = (
        ItemPosition(pidl=b"\x14\x00A\x00\x00", position=Point(x=-20, y=40)),
        ItemPosition(pidl=b"\x16\x00B\x00\x00", position=Point(x=180, y=206)),
    )

    shell_layout._set_positions(view, positions)

    assert len(calls) == 1
    count, pidls, points, flags = calls[0]
    assert count == 2
    assert flags == 0x80
    assert ctypes.string_at(pidls[0], 5) == positions[0].pidl
    assert ctypes.string_at(pidls[1], 5) == positions[1].pidl
    assert [(point.x, point.y) for point in points] == [(-20, 40), (180, 206)]


def test_set_positions_acquires_fresh_view_and_uninitializes_com(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    view = object()
    positions = (ItemPosition(pidl=b"pidl", position=Point(x=1, y=2)),)
    monkeypatch.setattr(shell_layout.pythoncom, "CoInitialize", lambda: events.append("init"))
    monkeypatch.setattr(
        shell_layout.pythoncom, "CoUninitialize", lambda: events.append("uninitialize")
    )
    monkeypatch.setattr(shell_layout, "_find_desktop_view", lambda: (view, object()))
    monkeypatch.setattr(
        shell_layout,
        "_set_positions",
        lambda actual_view, actual_positions: (
            events.append("position")
            if actual_view is view and actual_positions == positions
            else None
        ),
    )

    WindowsDesktopLayoutAdapter().set_positions(positions)

    assert events == ["init", "position", "uninitialize"]


def test_empty_position_request_does_not_initialize_com(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        shell_layout.pythoncom,
        "CoInitialize",
        lambda: pytest.fail("COM should not be initialized"),
    )

    WindowsDesktopLayoutAdapter().set_positions(())


def test_empty_pidl_is_rejected_before_com_initialization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        shell_layout.pythoncom,
        "CoInitialize",
        lambda: pytest.fail("COM should not be initialized"),
    )

    with pytest.raises(ValueError, match="empty PIDL"):
        WindowsDesktopLayoutAdapter().set_positions(
            (ItemPosition(pidl=b"", position=Point(x=0, y=0)),)
        )


def test_position_error_is_wrapped_and_com_is_uninitialized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    monkeypatch.setattr(shell_layout.pythoncom, "CoInitialize", lambda: events.append("init"))
    monkeypatch.setattr(
        shell_layout.pythoncom, "CoUninitialize", lambda: events.append("uninitialize")
    )
    monkeypatch.setattr(shell_layout, "_find_desktop_view", lambda: (object(), object()))

    def fail_positions(_view: Any, _positions: tuple[ItemPosition, ...]) -> None:
        raise OSError("Shell rejected positions")

    monkeypatch.setattr(shell_layout, "_set_positions", fail_positions)

    with pytest.raises(ShellLayoutError, match="Shell rejected positions"):
        WindowsDesktopLayoutAdapter().set_positions(
            (ItemPosition(pidl=b"pidl", position=Point(x=0, y=0)),)
        )

    assert events == ["init", "uninitialize"]


def test_view_flags_are_applied_through_folder_view_2(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    flag_calls: list[tuple[int, int]] = []
    view = SimpleNamespace(
        SetCurrentFolderFlags=lambda mask, flags: flag_calls.append((mask, flags))
    )
    monkeypatch.setattr(shell_layout.pythoncom, "CoInitialize", lambda: events.append("init"))
    monkeypatch.setattr(
        shell_layout.pythoncom, "CoUninitialize", lambda: events.append("uninitialize")
    )
    monkeypatch.setattr(shell_layout, "_find_desktop_view", lambda: (view, object()))

    WindowsDesktopLayoutAdapter().set_view_flags(0x5, 0x1)

    assert flag_calls == [(0x5, 0x1)]
    assert events == ["init", "uninitialize"]
