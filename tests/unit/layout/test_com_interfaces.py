from __future__ import annotations

import sys

import pytest

pytest.importorskip("comtypes", reason="Requires the Windows COM dependency")

from desktop_color_organizer.layout.windows.com_interfaces import (
    IFolderView,
    IFolderView2,
    IShellWindows,
)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows COM types")


def test_shell_windows_vtable_matches_the_type_library_order() -> None:
    assert [method.name for method in IShellWindows._methods_] == [
        "get_Count",
        "Item",
        "_NewEnum",
        "Register",
        "RegisterPending",
        "Revoke",
        "OnNavigate",
        "OnActivated",
        "FindWindowSW",
        "OnCreated",
        "ProcessAttachDetach",
    ]


def test_folder_flags_are_declared_on_folder_view_2_at_the_native_vtable_slot() -> None:
    base_names = [method.name for method in IFolderView._methods_]
    extension_names = [method.name for method in IFolderView2._methods_]

    assert "GetCurrentFolderFlags" not in base_names
    assert "SetCurrentFolderFlags" not in base_names
    assert 3 + (base_names + extension_names).index("GetCurrentFolderFlags") == 25


def test_desktop_shell_interface_iids_match_windows() -> None:
    assert str(IShellWindows._iid_) == "{85CB6900-4D95-11CF-960C-0080C7F4EE85}"
    assert str(IFolderView._iid_) == "{CDE725B0-CCC9-4519-917E-325D72FAB4CE}"
    assert str(IFolderView2._iid_) == "{1AF3A467-214F-4298-908E-06B03E0B39F9}"
