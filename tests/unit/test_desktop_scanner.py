from __future__ import annotations

import logging
from pathlib import Path

import pytest

from desktop_color_organizer.desktop_scanner import DesktopItem, DesktopScanner


class FakeShortcut:
    def __init__(self, target_path: str, icon_location: str) -> None:
        self.TargetPath = target_path
        self.IconLocation = icon_location


class FakeShell:
    def __init__(self, shortcuts: dict[str, tuple[str, str] | Exception]) -> None:
        self._shortcuts = shortcuts

    def CreateShortcut(self, lnk_path: str) -> FakeShortcut:
        shortcut_spec = self._shortcuts[Path(lnk_path).name]
        if isinstance(shortcut_spec, Exception):
            raise shortcut_spec
        return FakeShortcut(*shortcut_spec)


def make_lnk(directory: Path, filename: str) -> Path:
    lnk_path = directory / filename
    lnk_path.write_bytes(b"fake shortcut data")
    return lnk_path


def make_scanner(
    desktops: list[Path], shortcuts: dict[str, tuple[str, str] | Exception]
) -> DesktopScanner:
    shell = FakeShell(shortcuts)
    return DesktopScanner(desktop_paths=desktops, shortcut_factory=lambda: shell)


def test_scan_both_desktops_and_parse_icon_index(tmp_path: Path) -> None:
    public_desktop = tmp_path / "Public" / "Desktop"
    user_desktop = tmp_path / "User" / "Desktop"
    public_desktop.mkdir(parents=True)
    user_desktop.mkdir(parents=True)

    public_target = tmp_path / "public.exe"
    public_icon = tmp_path / "public.ico"
    user_target = tmp_path / "user.exe"
    user_icon = tmp_path / "user.ico"
    for file_path in (public_target, public_icon, user_target, user_icon):
        file_path.touch()

    public_lnk = make_lnk(public_desktop, "Shared Tool.lnk")
    user_lnk = make_lnk(user_desktop, "My Tool.lnk")
    scanner = make_scanner(
        [public_desktop, user_desktop],
        {
            public_lnk.name: (str(public_target), f'"{public_icon}",0'),
            user_lnk.name: (str(user_target), str(user_icon)),
        },
    )

    assert scanner.scan() == [
        DesktopItem(
            name="Shared Tool",
            target_path=str(public_target),
            icon_path=str(public_icon),
            lnk_path=str(public_lnk),
        ),
        DesktopItem(
            name="My Tool",
            target_path=str(user_target),
            icon_path=str(user_icon),
            lnk_path=str(user_lnk),
        ),
    ]


def test_deleted_target_is_logged_and_skipped(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    missing_target = tmp_path / "deleted.exe"
    broken_lnk = make_lnk(desktop, "Deleted App.lnk")
    scanner = make_scanner(
        [desktop], {broken_lnk.name: (str(missing_target), str(tmp_path / "icon.ico"))}
    )

    with caplog.at_level(logging.WARNING):
        assert scanner.scan() == []

    assert "目标不存在" in caplog.text
    assert "Deleted App.lnk" in caplog.text


def test_corrupt_lnk_is_logged_and_does_not_stop_scan(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    target = tmp_path / "working.exe"
    icon = tmp_path / "working.ico"
    target.touch()
    icon.touch()
    make_lnk(desktop, "A Corrupt.lnk")
    good_lnk = make_lnk(desktop, "B Good.lnk")
    scanner = make_scanner(
        [desktop],
        {
            "A Corrupt.lnk": ValueError("invalid shortcut"),
            good_lnk.name: (str(target), str(icon)),
        },
    )

    with caplog.at_level(logging.WARNING):
        items = scanner.scan()

    assert [item.name for item in items] == ["B Good"]
    assert "损坏或无法解析" in caplog.text
    assert "A Corrupt.lnk" in caplog.text


def test_shortcut_without_any_usable_icon_is_logged_and_skipped(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    document_target = tmp_path / "notes.txt"
    document_target.touch()
    no_icon_lnk = make_lnk(desktop, "No Icon.lnk")
    scanner = make_scanner([desktop], {no_icon_lnk.name: (str(document_target), "")})

    with caplog.at_level(logging.WARNING):
        assert scanner.scan() == []

    assert "没有可用图标" in caplog.text
    assert "No Icon.lnk" in caplog.text


def test_missing_icon_file_is_logged_and_skipped(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    target = tmp_path / "app.exe"
    target.touch()
    lnk_path = make_lnk(desktop, "Missing Icon.lnk")
    scanner = make_scanner([desktop], {lnk_path.name: (str(target), str(tmp_path / "missing.ico"))})

    with caplog.at_level(logging.WARNING):
        assert scanner.scan() == []

    assert "图标文件不存在" in caplog.text


def test_blank_icon_location_falls_back_to_executable_icon(tmp_path: Path) -> None:
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    target = tmp_path / "app.exe"
    target.touch()
    lnk_path = make_lnk(desktop, "Uses Own Icon.lnk")
    scanner = make_scanner([desktop], {lnk_path.name: (str(target), "")})

    items = scanner.scan()

    assert len(items) == 1
    assert items[0].icon_path == str(target)


def test_missing_desktop_directory_is_logged_and_skipped(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    missing_desktop = tmp_path / "missing" / "Desktop"
    scanner = make_scanner([missing_desktop], {})

    with caplog.at_level(logging.WARNING):
        assert scanner.scan() == []

    assert "桌面目录" in caplog.text


def test_non_lnk_files_are_ignored_and_extension_is_case_insensitive(tmp_path: Path) -> None:
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    target = tmp_path / "app.exe"
    icon = tmp_path / "app.ico"
    target.touch()
    icon.touch()
    (desktop / "notes.txt").write_text("not a shortcut", encoding="utf-8")
    lnk_path = make_lnk(desktop, "Uppercase.LNK")
    scanner = make_scanner([desktop], {lnk_path.name: (str(target), str(icon))})

    items = scanner.scan()

    assert [item.name for item in items] == ["Uppercase"]


def test_windows_environment_variables_are_expanded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    app_dir = tmp_path / "App"
    app_dir.mkdir()
    target = app_dir / "app.exe"
    icon = app_dir / "app.ico"
    target.touch()
    icon.touch()
    monkeypatch.setenv("FAKE_APP_DIR", str(app_dir))
    lnk_path = make_lnk(desktop, "Environment.lnk")
    scanner = make_scanner(
        [desktop],
        {lnk_path.name: ("%FAKE_APP_DIR%/app.exe", "%FAKE_APP_DIR%/app.ico,0")},
    )

    items = scanner.scan()

    assert items[0].target_path == str(target)
    assert items[0].icon_path == str(icon)


@pytest.mark.parametrize("expected_index", [12, -3])
def test_icon_location_preserves_index_and_resource_id(tmp_path: Path, expected_index: int) -> None:
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    target = tmp_path / "app.exe"
    icon = tmp_path / "app.ico"
    target.touch()
    icon.touch()
    lnk_path = make_lnk(desktop, "Indexed Icon.lnk")
    scanner = make_scanner([desktop], {lnk_path.name: (str(target), f'"{icon}",{expected_index}')})

    items = scanner.scan()

    assert items[0].icon_path == str(icon)
    assert items[0].icon_index == expected_index
