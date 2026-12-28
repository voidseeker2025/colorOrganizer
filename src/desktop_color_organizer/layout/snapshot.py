"""Versioned JSON persistence for desktop layout snapshots."""

from __future__ import annotations

import base64
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from desktop_color_organizer.layout.models import (
    DesktopShellItem,
    DisplayTopology,
    LayoutSnapshot,
    MonitorInfo,
    Point,
    Rect,
)

SNAPSHOT_VERSION = 1


class SnapshotError(ValueError):
    """Raised when a snapshot cannot be read or validated."""


def save_snapshot(snapshot: LayoutSnapshot, path: Path | str) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(_snapshot_to_dict(snapshot), ensure_ascii=False, indent=2, sort_keys=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(payload)
            temporary.write("\n")
            temporary.flush()
            os.fsync(temporary.fileno())
        temporary_path.replace(destination)
    except Exception:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise
    return destination


def load_snapshot(path: Path | str) -> LayoutSnapshot:
    source = Path(path)
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        return _snapshot_from_dict(data)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SnapshotError(f"Cannot read layout snapshot: {source}") from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise SnapshotError(f"Invalid layout snapshot: {source}") from exc


def _snapshot_to_dict(snapshot: LayoutSnapshot) -> dict[str, Any]:
    return {
        "version": snapshot.version,
        "created_at": snapshot.created_at.isoformat(),
        "folder_flags": snapshot.folder_flags,
        "icon_spacing": _point_to_dict(snapshot.icon_spacing),
        "display": _display_to_dict(snapshot.display),
        "items": [
            {
                "name": item.name,
                "parsing_path": item.parsing_path,
                "pidl": base64.b64encode(item.pidl).decode("ascii"),
                "position": _point_to_dict(item.position),
                "is_shortcut": item.is_shortcut,
            }
            for item in snapshot.items
        ],
    }


def _snapshot_from_dict(data: dict[str, Any]) -> LayoutSnapshot:
    if data["version"] != SNAPSHOT_VERSION:
        raise ValueError(f"Unsupported snapshot version: {data['version']}")
    created_at = datetime.fromisoformat(data["created_at"])
    if created_at.tzinfo is None:
        raise ValueError("Snapshot timestamp must include a timezone.")
    return LayoutSnapshot(
        version=SNAPSHOT_VERSION,
        created_at=created_at,
        items=tuple(_item_from_dict(item) for item in data["items"]),
        folder_flags=int(data["folder_flags"]),
        icon_spacing=_point_from_dict(data["icon_spacing"]),
        display=_display_from_dict(data["display"]),
    )


def _item_from_dict(data: dict[str, Any]) -> DesktopShellItem:
    return DesktopShellItem(
        name=str(data["name"]),
        parsing_path=str(data["parsing_path"]),
        pidl=base64.b64decode(data["pidl"], validate=True),
        position=_point_from_dict(data["position"]),
        is_shortcut=bool(data["is_shortcut"]),
    )


def _display_to_dict(display: DisplayTopology) -> dict[str, Any]:
    return {
        "virtual_screen": _rect_to_dict(display.virtual_screen),
        "monitors": [
            {
                "device_name": monitor.device_name,
                "bounds": _rect_to_dict(monitor.bounds),
                "work_area": _rect_to_dict(monitor.work_area),
                "is_primary": monitor.is_primary,
                "dpi": monitor.dpi,
            }
            for monitor in display.monitors
        ],
    }


def _display_from_dict(data: dict[str, Any]) -> DisplayTopology:
    return DisplayTopology(
        virtual_screen=_rect_from_dict(data["virtual_screen"]),
        monitors=tuple(
            MonitorInfo(
                device_name=str(monitor["device_name"]),
                bounds=_rect_from_dict(monitor["bounds"]),
                work_area=_rect_from_dict(monitor["work_area"]),
                is_primary=bool(monitor["is_primary"]),
                dpi=int(monitor["dpi"]) if monitor["dpi"] is not None else None,
            )
            for monitor in data["monitors"]
        ),
    )


def _point_to_dict(point: Point) -> dict[str, int]:
    return {"x": point.x, "y": point.y}


def _point_from_dict(data: dict[str, Any]) -> Point:
    return Point(x=int(data["x"]), y=int(data["y"]))


def _rect_to_dict(rect: Rect) -> dict[str, int]:
    return {"left": rect.left, "top": rect.top, "right": rect.right, "bottom": rect.bottom}


def _rect_from_dict(data: dict[str, Any]) -> Rect:
    return Rect(
        left=int(data["left"]),
        top=int(data["top"]),
        right=int(data["right"]),
        bottom=int(data["bottom"]),
    )
