"""Extract shortcut icons as Pillow images using native Windows APIs."""

# Log messages intentionally use Chinese punctuation for the application's Chinese UI.
# ruff: noqa: RUF001

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Protocol

from PIL import Image

from desktop_color_organizer.desktop_scanner import DesktopItem

logger = logging.getLogger(__name__)

_DIB_RGB_COLORS = 0
_BI_RGB = 0
_SHGFI_ICON = 0x000000100
_SHGFI_LARGEICON = 0x000000000
_HANDLE = ctypes.c_void_p


class IconBackend(Protocol):
    """The native operations needed by IconExtractor."""

    def extract_icon(
        self, icon_path: str, icon_index: int, size: tuple[int, int]
    ) -> Image.Image | None: ...


class _ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", _HANDLE),
        ("hbmColor", _HANDLE),
    ]


class _BITMAP(ctypes.Structure):
    _fields_ = [
        ("bmType", wintypes.LONG),
        ("bmWidth", wintypes.LONG),
        ("bmHeight", wintypes.LONG),
        ("bmWidthBytes", wintypes.LONG),
        ("bmPlanes", wintypes.WORD),
        ("bmBitsPixel", wintypes.WORD),
        ("bmBits", _HANDLE),
    ]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _SHFILEINFOW(ctypes.Structure):
    _fields_ = [
        ("hIcon", _HANDLE),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", wintypes.DWORD),
        ("szDisplayName", wintypes.WCHAR * 260),
        ("szTypeName", wintypes.WCHAR * 80),
    ]


class _WindowsIconBackend:
    def __init__(self) -> None:
        self._shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        self._configure_api()

    def _configure_api(self) -> None:
        self._shell32.ExtractIconExW.argtypes = [
            wintypes.LPCWSTR,
            ctypes.c_int,
            ctypes.POINTER(_HANDLE),
            ctypes.POINTER(_HANDLE),
            wintypes.UINT,
        ]
        self._shell32.ExtractIconExW.restype = wintypes.UINT
        self._shell32.SHGetFileInfoW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.POINTER(_SHFILEINFOW),
            wintypes.UINT,
            wintypes.UINT,
        ]
        self._shell32.SHGetFileInfoW.restype = ctypes.c_size_t

        self._user32.DestroyIcon.argtypes = [_HANDLE]
        self._user32.DestroyIcon.restype = wintypes.BOOL
        self._user32.GetIconInfo.argtypes = [_HANDLE, ctypes.POINTER(_ICONINFO)]
        self._user32.GetIconInfo.restype = wintypes.BOOL
        self._user32.GetDC.argtypes = [_HANDLE]
        self._user32.GetDC.restype = _HANDLE
        self._user32.ReleaseDC.argtypes = [_HANDLE, _HANDLE]
        self._user32.ReleaseDC.restype = ctypes.c_int

        self._gdi32.GetObjectW.argtypes = [_HANDLE, ctypes.c_int, _HANDLE]
        self._gdi32.GetObjectW.restype = ctypes.c_int
        self._gdi32.DeleteObject.argtypes = [_HANDLE]
        self._gdi32.DeleteObject.restype = wintypes.BOOL
        self._gdi32.GetDIBits.argtypes = [
            _HANDLE,
            _HANDLE,
            wintypes.UINT,
            wintypes.UINT,
            _HANDLE,
            ctypes.POINTER(_BITMAPINFOHEADER),
            wintypes.UINT,
        ]
        self._gdi32.GetDIBits.restype = ctypes.c_int

    def extract_icon(
        self, icon_path: str, icon_index: int, size: tuple[int, int]
    ) -> Image.Image | None:
        if not Path(icon_path).is_file():
            return None

        image = self._extract_icon_ex(icon_path, icon_index)
        if image is None:
            image = self._extract_shell_icon(icon_path)
        if image is None and Path(icon_path).suffix.lower() == ".ico":
            image = self._extract_with_pillow(icon_path)
        if image is None:
            return None
        if image.size != size:
            image = image.resize(size, Image.Resampling.LANCZOS)
        return image.convert("RGBA")

    def _extract_icon_ex(self, icon_path: str, icon_index: int) -> Image.Image | None:
        large_icon = _HANDLE()
        small_icon = _HANDLE()
        extracted = self._shell32.ExtractIconExW(
            icon_path,
            icon_index,
            ctypes.byref(large_icon),
            ctypes.byref(small_icon),
            1,
        )
        if extracted == 0:
            return None

        try:
            for icon_handle in (large_icon, small_icon):
                if icon_handle.value:
                    image = self._icon_to_image(icon_handle)
                    if image is not None:
                        return image
            return None
        finally:
            for icon_handle in (large_icon, small_icon):
                if icon_handle.value:
                    self._user32.DestroyIcon(icon_handle)

    def _extract_shell_icon(self, icon_path: str) -> Image.Image | None:
        file_info = _SHFILEINFOW()
        result = self._shell32.SHGetFileInfoW(
            icon_path,
            0,
            ctypes.byref(file_info),
            ctypes.sizeof(file_info),
            _SHGFI_ICON | _SHGFI_LARGEICON,
        )
        if result == 0 or not file_info.hIcon:
            return None
        try:
            return self._icon_to_image(file_info.hIcon)
        finally:
            self._user32.DestroyIcon(file_info.hIcon)

    def _extract_with_pillow(self, icon_path: str) -> Image.Image | None:
        try:
            with Image.open(icon_path) as image:
                return image.convert("RGBA")
        except (OSError, ValueError):
            return None

    def _icon_to_image(self, icon_handle: int | ctypes.c_void_p) -> Image.Image | None:
        icon_info = _ICONINFO()
        if not self._user32.GetIconInfo(icon_handle, ctypes.byref(icon_info)):
            return None

        try:
            bitmap_handle = icon_info.hbmColor or icon_info.hbmMask
            if not bitmap_handle:
                return None
            bitmap = _BITMAP()
            if not self._gdi32.GetObjectW(
                bitmap_handle, ctypes.sizeof(bitmap), ctypes.byref(bitmap)
            ):
                return None

            width = int(bitmap.bmWidth)
            height = int(bitmap.bmHeight)
            if width <= 0 or height <= 0:
                return None

            hdc = self._user32.GetDC(None)
            if not hdc:
                return None
            try:
                if icon_info.hbmColor:
                    return self._color_icon_to_image(hdc, icon_info, width, height)
                return self._monochrome_icon_to_image(hdc, icon_info.hbmMask, width, height)
            finally:
                self._user32.ReleaseDC(None, hdc)
        finally:
            if icon_info.hbmMask:
                self._gdi32.DeleteObject(icon_info.hbmMask)
            if icon_info.hbmColor:
                self._gdi32.DeleteObject(icon_info.hbmColor)

    def _color_icon_to_image(
        self, hdc: int, icon_info: _ICONINFO, width: int, height: int
    ) -> Image.Image | None:
        image = self._bitmap_to_image(hdc, icon_info.hbmColor, width, height)
        if image is None or image.getchannel("A").getextrema() != (0, 0):
            return image

        if icon_info.hbmMask:
            mask = self._bitmap_to_image(hdc, icon_info.hbmMask, width, height)
            if mask is not None:
                image.putalpha(self._mask_to_alpha(mask))
                return image
        image.putalpha(255)
        return image

    def _monochrome_icon_to_image(
        self, hdc: int, mask_handle: int, width: int, combined_height: int
    ) -> Image.Image | None:
        if combined_height % 2 != 0:
            return None
        height = combined_height // 2
        combined = self._bitmap_to_image(hdc, mask_handle, width, combined_height)
        if combined is None:
            return None
        image = combined.crop((0, height, width, combined_height))
        mask = combined.crop((0, 0, width, height))
        image.putalpha(self._mask_to_alpha(mask))
        return image

    def _bitmap_to_image(
        self, hdc: int, bitmap_handle: int, width: int, height: int
    ) -> Image.Image | None:
        bitmap_info = _BITMAPINFOHEADER()
        bitmap_info.biSize = ctypes.sizeof(bitmap_info)
        bitmap_info.biWidth = width
        bitmap_info.biHeight = -height
        bitmap_info.biPlanes = 1
        bitmap_info.biBitCount = 32
        bitmap_info.biCompression = _BI_RGB

        buffer = (ctypes.c_ubyte * (width * height * 4))()
        rows = self._gdi32.GetDIBits(
            hdc,
            bitmap_handle,
            0,
            height,
            buffer,
            ctypes.byref(bitmap_info),
            _DIB_RGB_COLORS,
        )
        if rows == 0:
            return None
        return Image.frombytes("RGBA", (width, height), bytes(buffer), "raw", "BGRA", 0, 1)

    @staticmethod
    def _mask_to_alpha(mask: Image.Image) -> Image.Image:
        return mask.getchannel("R").point(lambda value: 0 if value else 255)


def _default_backend() -> IconBackend:
    if sys.platform != "win32":
        raise OSError("Icon extraction requires Windows.")
    return _WindowsIconBackend()


class IconExtractor:
    """Extract one icon without letting a malformed resource stop a batch."""

    def __init__(
        self, size: tuple[int, int] = (32, 32), backend: IconBackend | None = None
    ) -> None:
        if size[0] <= 0 or size[1] <= 0:
            raise ValueError("Icon dimensions must be positive.")
        self._size = size
        self._backend = backend or _default_backend()

    def extract(self, item: DesktopItem) -> Image.Image | None:
        """Return an RGBA image, or log and return None when extraction fails."""

        try:
            image = self._backend.extract_icon(item.icon_path, item.icon_index, self._size)
        except Exception as exc:
            logger.warning("提取图标时发生错误，已跳过：%s（%s）", item.lnk_path, exc)
            return None
        if image is None:
            logger.warning("无法提取图标，已跳过：%s（图标：%s）", item.lnk_path, item.icon_path)
            return None
        return image.convert("RGBA")


def extract_icon(item: DesktopItem, size: tuple[int, int] = (32, 32)) -> Image.Image | None:
    """Convenience entry point for extracting one desktop item's icon."""

    return IconExtractor(size=size).extract(item)
