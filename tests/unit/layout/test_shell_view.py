from __future__ import annotations

import ctypes
import logging
import sys
from datetime import UTC
from types import SimpleNamespace
from typing import Any

import pytest

if sys.platform != "win32":
    pytest.skip("Requires Windows Shell APIs", allow_module_level=True)

from desktop_color_organizer.layout.models import (
    DesktopShellItem,
    DisplayTopology,
    LayoutSnapshot,
    Point,
    Rect,
)
from desktop_color_organizer.layout.windows import shell_view
from desktop_color_organizer.layout.windows.com_interfaces import STRRET
from desktop_color_organizer.layout.windows.shell_view import ShellViewError


class FakeEnum:
    def __init__(self, results: list[tuple[int | None, int]]) -> None:
        self._results = iter(results)

    def Next(self, count: int) -> tuple[int | None, int]:
        assert count == 1
        return next(self._results)


class FakeView:
    def __init__(self, enum: FakeEnum, positions: dict[int, Point] | None = None) -> None:
        self.enum = enum
        self.positions = positions or {}
        self.items_calls: list[tuple[int, Any]] = []

    def Items(self, flags: int, iid: Any) -> FakeEnum:
        self.items_calls.append((flags, iid))
        return self.enum

    def GetItemPosition(self, pidl: int) -> Point:
        return self.positions[pidl]


def make_shell_item() -> DesktopShellItem:
    return DesktopShellItem(
        name="Example",
        parsing_path=r"C:\Users\Public\Desktop\Example.lnk",
        pidl=b"\x14\x00\x00\x00",
        position=Point(x=28, y=2),
        is_shortcut=True,
    )


def make_display() -> DisplayTopology:
    return DisplayTopology(
        virtual_screen=Rect(left=0, top=0, right=1600, bottom=1000),
        monitors=(),
    )


def test_capture_acquires_fresh_view_and_always_uninitializes_com(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    view = SimpleNamespace(
        GetSpacing=lambda: Point(x=152, y=204),
        GetCurrentFolderFlags=lambda: 0x40200224,
    )
    folder = object()
    item = make_shell_item()
    display = make_display()
    monkeypatch.setattr(shell_view.pythoncom, "CoInitialize", lambda: events.append("init"))
    monkeypatch.setattr(
        shell_view.pythoncom, "CoUninitialize", lambda: events.append("uninitialize")
    )
    monkeypatch.setattr(shell_view, "_find_desktop_view", lambda: (view, folder))

    def read_items(actual_view: Any, actual_folder: Any) -> tuple[DesktopShellItem, ...]:
        assert actual_view is view
        assert actual_folder is folder
        return (item,)

    monkeypatch.setattr(shell_view, "_read_items", read_items)
    monkeypatch.setattr(shell_view, "capture_display_topology", lambda: display)

    snapshot = shell_view.DesktopShellReader().capture()

    assert isinstance(snapshot, LayoutSnapshot)
    assert snapshot.items == (item,)
    assert snapshot.folder_flags == 0x40200224
    assert snapshot.icon_spacing == Point(x=152, y=204)
    assert snapshot.display is display
    assert snapshot.created_at.tzinfo is UTC
    assert events == ["init", "uninitialize"]


def test_capture_wraps_shell_errors_and_still_uninitializes_com(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    monkeypatch.setattr(shell_view.pythoncom, "CoInitialize", lambda: events.append("init"))
    monkeypatch.setattr(
        shell_view.pythoncom, "CoUninitialize", lambda: events.append("uninitialize")
    )

    def fail_find() -> tuple[Any, Any]:
        raise OSError("desktop unavailable")

    monkeypatch.setattr(shell_view, "_find_desktop_view", fail_find)

    with pytest.raises(ShellViewError, match="desktop unavailable"):
        shell_view.DesktopShellReader().capture()

    assert events == ["init", "uninitialize"]


def test_read_items_copies_pidls_reads_positions_and_frees_native_memory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = ctypes.create_string_buffer(b"\x14\x00PIDL-A\x00\x00")
    second = ctypes.create_string_buffer(b"\x16\x00PIDL-B\x00\x00")
    first_address = ctypes.addressof(first)
    second_address = ctypes.addressof(second)
    sizes = {first_address: 10, second_address: 10}
    positions = {
        first_address: Point(x=-20, y=40),
        second_address: Point(x=180, y=206),
    }
    view = FakeView(
        FakeEnum([(first_address, 1), (second_address, 1), (None, 0)]),
        positions,
    )
    freed: list[int] = []
    shell32 = SimpleNamespace(ILGetSize=lambda pidl: sizes[pidl])
    monkeypatch.setattr(shell_view, "_shell_apis", lambda: (shell32, object()))
    monkeypatch.setattr(shell_view, "_CoTaskMemFree", freed.append)

    def display_name(_shlwapi: Any, _folder: Any, pidl: int, flags: int) -> str:
        if flags == shell_view._SHGDN_NORMAL:
            return "Shortcut" if pidl == first_address else "System item"
        return (
            r"C:\Users\Public\Desktop\Shortcut.LNK"
            if pidl == first_address
            else "::{645FF040-5081-101B-9F08-00AA002F954E}"
        )

    monkeypatch.setattr(shell_view, "_display_name", display_name)

    items = shell_view._read_items(view, object())

    assert items == (
        DesktopShellItem(
            name="Shortcut",
            parsing_path=r"C:\Users\Public\Desktop\Shortcut.LNK",
            pidl=ctypes.string_at(first_address, 10),
            position=Point(x=-20, y=40),
            is_shortcut=True,
        ),
        DesktopShellItem(
            name="System item",
            parsing_path="::{645FF040-5081-101B-9F08-00AA002F954E}",
            pidl=ctypes.string_at(second_address, 10),
            position=Point(x=180, y=206),
            is_shortcut=False,
        ),
    )
    assert view.items_calls == [(2, shell_view.IEnumIDList._iid_)]
    assert freed == [first_address, second_address]


def test_read_items_frees_current_pidl_when_item_processing_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    native_pidl = ctypes.create_string_buffer(b"\x14\x00\x00\x00")
    address = ctypes.addressof(native_pidl)
    view = FakeView(FakeEnum([(address, 1), (None, 0)]), {address: Point(x=0, y=0)})
    freed: list[int] = []
    monkeypatch.setattr(
        shell_view,
        "_shell_apis",
        lambda: (SimpleNamespace(ILGetSize=lambda _pidl: 4), object()),
    )
    monkeypatch.setattr(shell_view, "_CoTaskMemFree", freed.append)

    def fail_display_name(*_args: Any) -> str:
        raise RuntimeError("invalid item")

    monkeypatch.setattr(shell_view, "_display_name", fail_display_name)

    with pytest.raises(RuntimeError, match="invalid item"):
        shell_view._read_items(view, object())

    assert freed == [address]


def test_missing_parsing_path_falls_back_to_display_name(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    native_pidl = ctypes.create_string_buffer(b"\x14\x00\x00\x00")
    address = ctypes.addressof(native_pidl)
    view = FakeView(FakeEnum([(address, 1), (None, 0)]), {address: Point(x=4, y=8)})
    monkeypatch.setattr(
        shell_view,
        "_shell_apis",
        lambda: (SimpleNamespace(ILGetSize=lambda _pidl: 4), object()),
    )
    monkeypatch.setattr(shell_view, "_CoTaskMemFree", lambda _pidl: None)

    def display_name(_shlwapi: Any, _folder: Any, _pidl: int, flags: int) -> str:
        if flags == shell_view._SHGDN_FORPARSING:
            raise OSError("no parsing path")
        return "Virtual item"

    monkeypatch.setattr(shell_view, "_display_name", display_name)

    with caplog.at_level(logging.WARNING):
        items = shell_view._read_items(view, object())

    assert items[0].parsing_path == "Virtual item"
    assert not items[0].is_shortcut
    assert "no parsing path" in caplog.text


def test_display_name_uses_shell_folder_and_frees_returned_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    text = ctypes.create_unicode_buffer("新建 文本文档")
    freed: list[int] = []

    class Folder:
        def __init__(self) -> None:
            self.calls: list[tuple[int, int]] = []

        def GetDisplayNameOf(self, pidl: int, flags: int) -> STRRET:
            self.calls.append((pidl, flags))
            return STRRET()

    folder = Folder()

    def str_ret_to_str(_value: Any, _pidl: int, output: Any) -> int:
        ctypes.cast(output, ctypes.POINTER(ctypes.c_void_p)).contents.value = ctypes.addressof(text)
        return 0

    shlwapi = SimpleNamespace(StrRetToStrW=str_ret_to_str)
    monkeypatch.setattr(shell_view, "_CoTaskMemFree", freed.append)

    result = shell_view._display_name(shlwapi, folder, 123, shell_view._SHGDN_NORMAL)

    assert result == "新建 文本文档"
    assert folder.calls == [(123, shell_view._SHGDN_NORMAL)]
    assert freed == [ctypes.addressof(text)]
