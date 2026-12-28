"""Read desktop identities and positions through the supported IFolderView COM API."""

from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes
from datetime import UTC, datetime
from typing import Any, Protocol, cast

import pythoncom
from comtypes.automation import VARIANT
from comtypes.client import CreateObject

from desktop_color_organizer.layout.models import (
    DesktopShellItem,
    LayoutSnapshot,
    Point,
)
from desktop_color_organizer.layout.snapshot import SNAPSHOT_VERSION
from desktop_color_organizer.layout.windows.com_interfaces import (
    CLSID_SHELL_WINDOWS,
    IID_IUNKNOWN,
    POINT,
    SID_TOP_LEVEL_BROWSER,
    STRRET,
    IEnumIDList,
    IFolderView2,
    IServiceProvider,
    IShellBrowser,
    IShellFolder,
    IShellWindows,
)
from desktop_color_organizer.layout.windows.display import capture_display_topology

logger = logging.getLogger(__name__)

_SWC_DESKTOP = 8
_SWFO_NEEDDISPATCH = 1
_SVGIO_ALLVIEW = 2
_SHGDN_NORMAL = 0
_SHGDN_FORPARSING = 0x8000

_ole32 = ctypes.OleDLL("ole32")
_CoTaskMemFree = _ole32.CoTaskMemFree
_CoTaskMemFree.argtypes = [ctypes.c_void_p]
_CoTaskMemFree.restype = None


class ShellViewError(RuntimeError):
    """Raised when the current desktop does not expose a compatible Shell view."""


class _ItemEnumerator(Protocol):
    def Next(self, count: int) -> tuple[int | None, int]: ...


class _DesktopFolder(Protocol):
    def GetDisplayNameOf(self, pidl: int, flags: int) -> STRRET: ...


class _DesktopView(Protocol):
    def GetFolder(self, iid: Any) -> _DesktopFolder: ...

    def Items(self, flags: int, iid: Any) -> _ItemEnumerator: ...

    def GetItemPosition(self, pidl: int) -> POINT: ...

    def GetSpacing(self) -> POINT: ...

    def GetCurrentFolderFlags(self) -> int: ...


class DesktopShellReader:
    """Acquire a fresh desktop view for every read-only snapshot."""

    def capture(self) -> LayoutSnapshot:
        pythoncom.CoInitialize()
        try:
            view, folder = _find_desktop_view()
            items = _read_items(view, folder)
            spacing = view.GetSpacing()
            return LayoutSnapshot(
                version=SNAPSHOT_VERSION,
                created_at=datetime.now(UTC),
                items=items,
                folder_flags=int(view.GetCurrentFolderFlags()),
                icon_spacing=Point(x=int(spacing.x), y=int(spacing.y)),
                display=capture_display_topology(),
            )
        except Exception as exc:
            raise ShellViewError(f"Cannot read the Windows desktop Shell view: {exc}") from exc
        finally:
            pythoncom.CoUninitialize()


def capture_desktop_snapshot() -> LayoutSnapshot:
    return DesktopShellReader().capture()


def _find_desktop_view() -> tuple[_DesktopView, _DesktopFolder]:
    shell_windows: Any = CreateObject(CLSID_SHELL_WINDOWS, interface=IShellWindows)
    location = cast(Any, VARIANT)(0)
    empty = cast(Any, VARIANT)()
    _, dispatch = shell_windows.FindWindowSW(
        location,
        empty,
        _SWC_DESKTOP,
        _SWFO_NEEDDISPATCH,
    )
    provider = dispatch.QueryInterface(IServiceProvider)
    browser_unknown = provider.QueryService(SID_TOP_LEVEL_BROWSER, IID_IUNKNOWN)
    browser = browser_unknown.QueryInterface(IShellBrowser)
    shell_view = browser.QueryActiveShellView()
    view = shell_view.QueryInterface(IFolderView2)
    folder = view.GetFolder(IShellFolder._iid_)
    return view, folder


def _read_items(view: _DesktopView, folder: _DesktopFolder) -> tuple[DesktopShellItem, ...]:
    enum = view.Items(_SVGIO_ALLVIEW, IEnumIDList._iid_)
    shell32, shlwapi = _shell_apis()
    items: list[DesktopShellItem] = []
    while True:
        pidl, fetched = enum.Next(1)
        if not pidl or fetched == 0:
            break
        try:
            name = _display_name(shlwapi, folder, pidl, _SHGDN_NORMAL)
            try:
                parsing_path = _display_name(shlwapi, folder, pidl, _SHGDN_FORPARSING)
            except OSError as exc:
                logger.warning("Shell item has no parsing path; using its display name: %s", exc)
                parsing_path = name
            pidl_size = int(shell32.ILGetSize(pidl))
            pidl_bytes = ctypes.string_at(pidl, pidl_size)
            position = view.GetItemPosition(pidl)
            items.append(
                DesktopShellItem(
                    name=name,
                    parsing_path=parsing_path,
                    pidl=pidl_bytes,
                    position=Point(x=int(position.x), y=int(position.y)),
                    is_shortcut=parsing_path.casefold().endswith(".lnk"),
                )
            )
        finally:
            _CoTaskMemFree(pidl)
    return tuple(items)


def _display_name(
    shlwapi: ctypes.WinDLL,
    folder: _DesktopFolder,
    pidl: int,
    flags: int,
) -> str:
    value = folder.GetDisplayNameOf(pidl, flags)
    output = ctypes.c_void_p()
    result = shlwapi.StrRetToStrW(ctypes.byref(value), pidl, ctypes.byref(output))
    if result != 0:
        raise OSError(result, "StrRetToStrW failed")
    output_address = output.value
    if output_address is None:
        raise OSError("StrRetToStrW returned a null string pointer")
    try:
        return ctypes.wstring_at(output_address)
    finally:
        _CoTaskMemFree(output_address)


def _shell_apis() -> tuple[ctypes.WinDLL, ctypes.WinDLL]:
    shell32 = ctypes.WinDLL("shell32")
    shlwapi = ctypes.WinDLL("shlwapi")
    shell32.ILGetSize.argtypes = [wintypes.HANDLE]
    shell32.ILGetSize.restype = wintypes.UINT
    shlwapi.StrRetToStrW.argtypes = [
        ctypes.POINTER(STRRET),
        wintypes.HANDLE,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    shlwapi.StrRetToStrW.restype = ctypes.c_long
    return shell32, shlwapi
