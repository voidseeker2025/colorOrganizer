"""Read-only display topology capture for layout snapshots."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

import win32api

from desktop_color_organizer.layout.models import DisplayTopology, MonitorInfo, Rect

_MONITORINFOF_PRIMARY = 1
_MDT_EFFECTIVE_DPI = 0
_SM_XVIRTUALSCREEN = 76
_SM_YVIRTUALSCREEN = 77
_SM_CXVIRTUALSCREEN = 78
_SM_CYVIRTUALSCREEN = 79


def capture_display_topology() -> DisplayTopology:
    left = win32api.GetSystemMetrics(_SM_XVIRTUALSCREEN)
    top = win32api.GetSystemMetrics(_SM_YVIRTUALSCREEN)
    virtual_screen = Rect(
        left=left,
        top=top,
        right=left + win32api.GetSystemMetrics(_SM_CXVIRTUALSCREEN),
        bottom=top + win32api.GetSystemMetrics(_SM_CYVIRTUALSCREEN),
    )
    monitors: list[MonitorInfo] = []
    for monitor_handle, _, _ in win32api.EnumDisplayMonitors():
        info = win32api.GetMonitorInfo(monitor_handle)
        monitors.append(
            MonitorInfo(
                device_name=str(info["Device"]),
                bounds=Rect(*info["Monitor"]),
                work_area=Rect(*info["Work"]),
                is_primary=bool(info["Flags"] & _MONITORINFOF_PRIMARY),
                dpi=_effective_dpi(int(monitor_handle)),
            )
        )
    return DisplayTopology(
        virtual_screen=virtual_screen,
        monitors=tuple(monitors),
    )


def _effective_dpi(monitor_handle: int) -> int | None:
    shcore = ctypes.WinDLL("shcore")
    get_dpi = shcore.GetDpiForMonitor
    get_dpi.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.POINTER(wintypes.UINT),
        ctypes.POINTER(wintypes.UINT),
    ]
    get_dpi.restype = ctypes.c_long
    dpi_x = wintypes.UINT()
    dpi_y = wintypes.UINT()
    result = get_dpi(monitor_handle, _MDT_EFFECTIVE_DPI, ctypes.byref(dpi_x), ctypes.byref(dpi_y))
    return int(dpi_x.value) if result == 0 else None
