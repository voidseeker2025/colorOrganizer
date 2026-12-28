"""Apply item positions and folder flags through the supported IFolderView APIs."""

from __future__ import annotations

import ctypes
from typing import Any, cast

import pythoncom

from desktop_color_organizer.layout.models import ItemPosition, LayoutSnapshot
from desktop_color_organizer.layout.windows.com_interfaces import POINT
from desktop_color_organizer.layout.windows.shell_view import (
    DesktopShellReader,
    _find_desktop_view,
)

_SVSI_POSITIONITEM = 0x80


class ShellLayoutError(RuntimeError):
    """Raised when the Shell cannot apply the requested desktop layout state."""


class WindowsDesktopLayoutAdapter:
    def capture(self) -> LayoutSnapshot:
        return DesktopShellReader().capture()

    def set_positions(self, positions: tuple[ItemPosition, ...]) -> None:
        if not positions:
            return
        if any(not item.pidl for item in positions):
            raise ValueError("Cannot position an item with an empty PIDL.")
        pythoncom.CoInitialize()
        try:
            view, _ = _find_desktop_view()
            _set_positions(view, positions)
        except Exception as exc:
            raise ShellLayoutError(f"Cannot position Windows desktop items: {exc}") from exc
        finally:
            pythoncom.CoUninitialize()

    def set_view_flags(self, mask: int, flags: int) -> None:
        pythoncom.CoInitialize()
        try:
            view, _ = _find_desktop_view()
            cast(Any, view).SetCurrentFolderFlags(mask, flags)
        except Exception as exc:
            raise ShellLayoutError(f"Cannot restore Windows desktop view flags: {exc}") from exc
        finally:
            pythoncom.CoUninitialize()


def _set_positions(view: Any, positions: tuple[ItemPosition, ...]) -> None:
    buffers = [ctypes.create_string_buffer(item.pidl, len(item.pidl)) for item in positions]
    pidls = (ctypes.c_void_p * len(buffers))(*(ctypes.addressof(buffer) for buffer in buffers))
    points = (POINT * len(positions))(
        *(POINT(item.position.x, item.position.y) for item in positions)
    )
    view.SelectAndPositionItems(len(positions), pidls, points, _SVSI_POSITIONITEM)
