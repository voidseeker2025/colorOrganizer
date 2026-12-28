from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from desktop_color_organizer.desktop_scanner import DesktopItem
from desktop_color_organizer.icon_extractor import IconExtractor

pytestmark = [
    pytest.mark.integration,
    pytest.mark.windows,
    pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows icon APIs"),
]


def make_item(icon_path: Path, icon_index: int = 0) -> DesktopItem:
    return DesktopItem(
        name=icon_path.stem,
        target_path=str(icon_path),
        icon_path=str(icon_path),
        lnk_path=str(icon_path.with_suffix(".lnk")),
        icon_index=icon_index,
    )


def test_extract_icon_from_system_resource_library() -> None:
    shell32 = Path(os.environ["SYSTEMROOT"]) / "System32" / "shell32.dll"

    image = IconExtractor(size=(32, 32)).extract(make_item(shell32, icon_index=3))

    assert image is not None
    assert image.mode == "RGBA"
    assert image.size == (32, 32)
    assert image.getchannel("A").getbbox() is not None


def test_extract_generated_ico_preserves_transparency(tmp_path: Path) -> None:
    icon_path = tmp_path / "transparent.ico"
    source = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    ImageDraw.Draw(source).rectangle((8, 8, 23, 23), fill=(255, 0, 0, 255))
    source.save(icon_path, format="ICO", sizes=[(16, 16), (32, 32)])

    image = IconExtractor().extract(make_item(icon_path))

    assert image is not None
    assert image.size == (32, 32)
    assert image.getpixel((0, 0))[3] == 0
    assert image.getpixel((16, 16)) == (255, 0, 0, 255)


def test_shell_icon_fallback_handles_non_resource_files(tmp_path: Path) -> None:
    document = tmp_path / "document.txt"
    document.write_text("icon fallback", encoding="utf-8")

    image = IconExtractor().extract(make_item(document))

    assert image is not None
    assert image.mode == "RGBA"
    assert image.getchannel("A").getbbox() is not None


def test_missing_native_icon_returns_none(tmp_path: Path) -> None:
    image = IconExtractor().extract(make_item(tmp_path / "missing.ico"))

    assert image is None
