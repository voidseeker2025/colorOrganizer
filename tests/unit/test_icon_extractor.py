from __future__ import annotations

import logging

import pytest
from PIL import Image

from desktop_color_organizer import icon_extractor
from desktop_color_organizer.desktop_scanner import DesktopItem
from desktop_color_organizer.icon_extractor import IconExtractor, extract_icon


class FakeBackend:
    def __init__(self, *results: Image.Image | Exception | None) -> None:
        self._results = list(results)
        self.calls: list[tuple[str, int, tuple[int, int]]] = []

    def extract_icon(
        self, icon_path: str, icon_index: int, size: tuple[int, int]
    ) -> Image.Image | None:
        self.calls.append((icon_path, icon_index, size))
        result = self._results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def make_item(icon_index: int = 0) -> DesktopItem:
    return DesktopItem(
        name="Example",
        target_path=r"C:\Apps\example.exe",
        icon_path=r"C:\Apps\resources.dll",
        lnk_path=r"C:\Users\Public\Desktop\Example.lnk",
        icon_index=icon_index,
    )


def test_extract_forwards_icon_location_and_returns_rgba() -> None:
    backend = FakeBackend(Image.new("RGB", (48, 48), (10, 20, 30)))
    item = make_item(icon_index=7)
    extractor = IconExtractor(size=(48, 24), backend=backend)

    image = extractor.extract(item)

    assert backend.calls == [(item.icon_path, 7, (48, 24))]
    assert image is not None
    assert image.mode == "RGBA"
    assert image.getpixel((0, 0)) == (10, 20, 30, 255)


def test_failed_extraction_is_logged_and_returns_none(
    caplog: pytest.LogCaptureFixture,
) -> None:
    backend = FakeBackend(None)
    item = make_item()

    with caplog.at_level(logging.WARNING):
        image = IconExtractor(backend=backend).extract(item)

    assert image is None
    assert "无法提取图标" in caplog.text
    assert item.lnk_path in caplog.text
    assert item.icon_path in caplog.text


def test_backend_error_is_logged_and_does_not_prevent_later_extractions(
    caplog: pytest.LogCaptureFixture,
) -> None:
    backend = FakeBackend(OSError("invalid resource"), Image.new("RGBA", (32, 32)))
    extractor = IconExtractor(backend=backend)

    with caplog.at_level(logging.WARNING):
        assert extractor.extract(make_item()) is None
        image = extractor.extract(make_item())

    assert image is not None
    assert len(backend.calls) == 2
    assert "提取图标时发生错误" in caplog.text
    assert "invalid resource" in caplog.text


@pytest.mark.parametrize("size", [(0, 32), (32, 0), (-1, 32), (32, -1)])
def test_invalid_icon_dimensions_are_rejected(size: tuple[int, int]) -> None:
    with pytest.raises(ValueError, match="dimensions must be positive"):
        IconExtractor(size=size, backend=FakeBackend())


def test_convenience_entry_point_uses_requested_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    backend = FakeBackend(Image.new("RGBA", (16, 16)))
    monkeypatch.setattr(icon_extractor, "_default_backend", lambda: backend)

    image = extract_icon(make_item(), size=(64, 64))

    assert image is not None
    assert backend.calls[0][2] == (64, 64)
