"""Domain models for desktop snapshots, item positioning, and display topology."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Point:
    x: int
    y: int


@dataclass(frozen=True, slots=True)
class ItemPosition:
    pidl: bytes
    position: Point


@dataclass(frozen=True, slots=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int


@dataclass(frozen=True, slots=True)
class MonitorInfo:
    device_name: str
    bounds: Rect
    work_area: Rect
    is_primary: bool
    dpi: int | None


@dataclass(frozen=True, slots=True)
class DisplayTopology:
    virtual_screen: Rect
    monitors: tuple[MonitorInfo, ...]


@dataclass(frozen=True, slots=True)
class DesktopShellItem:
    """A desktop item whose PIDL bytes are relative to the desktop Shell folder."""

    name: str
    parsing_path: str
    pidl: bytes
    position: Point
    is_shortcut: bool


@dataclass(frozen=True, slots=True)
class LayoutSnapshot:
    version: int
    created_at: datetime
    items: tuple[DesktopShellItem, ...]
    folder_flags: int
    icon_spacing: Point
    display: DisplayTopology
