from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

if sys.platform != "win32":
    pytest.skip("Requires Windows display APIs", allow_module_level=True)

from desktop_color_organizer.layout.models import MonitorInfo, Rect
from desktop_color_organizer.layout.windows import display


def test_display_topology_includes_virtual_screen_offset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metrics = {76: -1920, 77: -200, 78: 5440, 79: 1280}
    monitor_handle = 42
    monkeypatch.setattr(display.win32api, "GetSystemMetrics", metrics.__getitem__)
    monkeypatch.setattr(
        display.win32api,
        "EnumDisplayMonitors",
        lambda: [(monitor_handle, None, (0, 0, 0, 0))],
    )
    monkeypatch.setattr(
        display.win32api,
        "GetMonitorInfo",
        lambda handle: {
            "Device": r"\\.\DISPLAY2",
            "Monitor": (-1920, -200, 0, 880),
            "Work": (-1920, -200, 0, 832),
            "Flags": 0,
        },
    )
    monkeypatch.setattr(display, "_effective_dpi", lambda handle: 120)

    topology = display.capture_display_topology()

    assert topology.virtual_screen == Rect(left=-1920, top=-200, right=3520, bottom=1080)
    assert topology.monitors == (
        MonitorInfo(
            device_name=r"\\.\DISPLAY2",
            bounds=Rect(left=-1920, top=-200, right=0, bottom=880),
            work_area=Rect(left=-1920, top=-200, right=0, bottom=832),
            is_primary=False,
            dpi=120,
        ),
    )


@pytest.mark.parametrize(("result", "expected"), [(0, 120), (1, None)])
def test_effective_dpi_handles_success_and_failure(
    monkeypatch: pytest.MonkeyPatch, result: int, expected: int | None
) -> None:
    get_dpi = Mock()

    def read_dpi(_handle: int, _mode: int, dpi_x: Any, _dpi_y: Any) -> int:
        ctypes.cast(dpi_x, ctypes.POINTER(wintypes.UINT)).contents.value = 120
        return result

    get_dpi.side_effect = read_dpi
    monkeypatch.setattr(
        display.ctypes, "WinDLL", lambda _name: SimpleNamespace(GetDpiForMonitor=get_dpi)
    )

    assert display._effective_dpi(42) == expected
