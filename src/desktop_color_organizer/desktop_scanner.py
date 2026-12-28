"""Scan Windows desktop shortcuts without letting one bad shortcut stop a scan."""

# Log messages intentionally use Chinese punctuation for the application's Chinese UI.
# ruff: noqa: RUF001

from __future__ import annotations

import logging
import os
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

logger = logging.getLogger(__name__)

_WINDOWS_ENV_VAR = re.compile(r"%([^%]+)%")
_ICON_CONTAINER_SUFFIXES = {".exe", ".dll", ".cpl", ".ocx", ".scr", ".ico"}


@dataclass(frozen=True, slots=True)
class DesktopItem:
    """The shortcut information needed by the later icon-processing modules."""

    name: str
    target_path: str
    icon_path: str
    lnk_path: str
    icon_index: int = 0


class Shortcut(Protocol):
    """The part of a WScript shortcut object used by this module."""

    TargetPath: str
    IconLocation: str


class ShortcutShell(Protocol):
    """The part of WScript.Shell used by this module."""

    def CreateShortcut(self, lnk_path: str) -> Shortcut: ...


ShortcutFactory = Callable[[], ShortcutShell]


def default_desktop_paths() -> tuple[Path, Path]:
    """Return the shared and current-user desktop directories."""

    public_root = Path(os.environ.get("PUBLIC", r"C:\Users\Public"))
    user_root = Path(os.environ["USERPROFILE"]) if "USERPROFILE" in os.environ else Path.home()
    return public_root / "Desktop", user_root / "Desktop"


def _default_shortcut_factory() -> ShortcutShell:
    # Import lazily so tests and non-Windows development do not require pywin32.
    from win32com.client import Dispatch

    return cast(ShortcutShell, Dispatch("WScript.Shell"))


def _clean_path(raw_path: str) -> Path | None:
    value = str(raw_path or "").strip().strip('"').strip()
    if not value:
        return None

    value = _WINDOWS_ENV_VAR.sub(
        lambda match: os.environ.get(match.group(1), match.group(0)), value
    )
    return Path(os.path.expandvars(value)).expanduser()


def _icon_location(icon_location: str) -> tuple[Path | None, int]:
    # WScript stores an icon as "C:\\path\\icon.ico,0"; negative values are resource IDs.
    value = str(icon_location or "").strip()
    icon_index = 0
    match = re.search(r",\s*(-?\d+)$", value)
    if match is not None:
        icon_index = int(match.group(1))
        value = value[: match.start()]
    return _clean_path(value), icon_index


class DesktopScanner:
    """Scan desktop directories and convert valid shortcuts to DesktopItem objects."""

    def __init__(
        self,
        desktop_paths: Iterable[Path | str] | None = None,
        shortcut_factory: ShortcutFactory | None = None,
    ) -> None:
        self._desktop_paths = (
            tuple(Path(path) for path in desktop_paths)
            if desktop_paths is not None
            else default_desktop_paths()
        )
        self._shortcut_factory = shortcut_factory or _default_shortcut_factory
        self._shell: ShortcutShell | None = None

    def scan(self) -> list[DesktopItem]:
        """Return valid shortcuts; log and skip unavailable folders and invalid shortcuts."""

        items: list[DesktopItem] = []
        for desktop_path in self._desktop_paths:
            try:
                if not desktop_path.is_dir():
                    logger.warning("跳过不存在的桌面目录：%s", desktop_path)
                    continue
                lnk_paths = sorted(
                    (
                        path
                        for path in desktop_path.iterdir()
                        if path.is_file() and path.suffix.lower() == ".lnk"
                    ),
                    key=lambda path: path.name.casefold(),
                )
            except OSError as exc:
                logger.warning("无法读取桌面目录，已跳过：%s（%s）", desktop_path, exc)
                continue

            for lnk_path in lnk_paths:
                try:
                    item = self._read_item(lnk_path)
                except Exception as exc:
                    # COM and pywin32 use several exception types for malformed shortcuts.
                    logger.warning("快捷方式损坏或无法解析，已跳过：%s（%s）", lnk_path, exc)
                    continue
                if item is not None:
                    items.append(item)
        return items

    def _get_shell(self) -> ShortcutShell:
        if self._shell is None:
            self._shell = self._shortcut_factory()
        return self._shell

    def _read_item(self, lnk_path: Path) -> DesktopItem | None:
        shortcut = self._get_shell().CreateShortcut(str(lnk_path))
        target_path = _clean_path(shortcut.TargetPath)
        if target_path is None or not target_path.is_file():
            logger.warning(
                "快捷方式的目标不存在，已跳过：%s（目标：%s）",
                lnk_path,
                target_path or shortcut.TargetPath,
            )
            return None

        icon_path, icon_index = _icon_location(shortcut.IconLocation)
        if icon_path is None:
            if target_path.suffix.lower() not in _ICON_CONTAINER_SUFFIXES:
                logger.warning("快捷方式没有可用图标，已跳过：%s", lnk_path)
                return None
            icon_path = target_path
            icon_index = 0
            logger.info("快捷方式未指定图标，使用目标程序图标：%s", lnk_path)

        if not icon_path.is_file():
            logger.warning("快捷方式的图标文件不存在，已跳过：%s（图标：%s）", lnk_path, icon_path)
            return None

        return DesktopItem(
            name=lnk_path.stem,
            target_path=str(target_path),
            icon_path=str(icon_path),
            lnk_path=str(lnk_path),
            icon_index=icon_index,
        )


def scan_desktops(desktop_paths: Iterable[Path | str] | None = None) -> list[DesktopItem]:
    """Convenience entry point for scanning the two Windows desktop directories."""

    return DesktopScanner(desktop_paths=desktop_paths).scan()
