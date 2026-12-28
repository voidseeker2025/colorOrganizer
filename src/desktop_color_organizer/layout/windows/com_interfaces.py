"""Minimal COM declarations used by the supported desktop Shell view API."""

from __future__ import annotations

from ctypes import (
    POINTER,
    Structure,
    Union,
    c_char,
    c_int,
    c_long,
    c_short,
    c_uint,
    c_ulong,
    c_void_p,
    c_wchar_p,
)
from typing import Any, ClassVar, cast

from comtypes import COMMETHOD, HRESULT, IUnknown
from comtypes import GUID as _GUID
from comtypes.automation import VARIANT, IDispatch

GUID = cast(Any, _GUID)

CLSID_SHELL_WINDOWS = GUID("{9BA05972-F6A8-11CF-A442-00A0C90A8F39}")
SID_TOP_LEVEL_BROWSER = GUID("{4C96BE40-915C-11CF-99D3-00AA004AE837}")
IID_IUNKNOWN = GUID("{00000000-0000-0000-C000-000000000046}")


def _com_method(restype: Any, name: str, *arguments: Any) -> Any:
    parameters = tuple(
        ([arguments[index]], arguments[index + 1]) for index in range(0, len(arguments), 2)
    )
    return COMMETHOD([], restype, name, *parameters)


class IServiceProvider(IUnknown):
    _iid_ = GUID("{6D5140C1-7436-11CE-8034-00AA006009FA}")
    _methods_: ClassVar[list[Any]] = [
        _com_method(
            HRESULT,
            "QueryService",
            "in",
            POINTER(GUID),
            "in",
            POINTER(GUID),
            "out",
            POINTER(POINTER(IUnknown)),
        )
    ]


class IShellWindows(IDispatch):
    _iid_ = GUID("{85CB6900-4D95-11CF-960C-0080C7F4EE85}")
    _methods_: ClassVar[list[Any]] = [
        _com_method(HRESULT, "get_Count", "out", POINTER(c_long)),
        _com_method(HRESULT, "Item", "in", VARIANT, "out", POINTER(POINTER(IDispatch))),
        _com_method(HRESULT, "_NewEnum", "out", POINTER(POINTER(IUnknown))),
        _com_method(
            HRESULT,
            "Register",
            "in",
            POINTER(IDispatch),
            "in",
            c_long,
            "in",
            c_long,
            "out",
            POINTER(c_long),
        ),
        _com_method(
            HRESULT,
            "RegisterPending",
            "in",
            c_long,
            "in",
            POINTER(VARIANT),
            "in",
            POINTER(VARIANT),
            "in",
            c_long,
            "out",
            POINTER(c_long),
        ),
        _com_method(HRESULT, "Revoke", "in", c_long),
        _com_method(HRESULT, "OnNavigate", "in", c_long, "in", POINTER(VARIANT)),
        _com_method(HRESULT, "OnActivated", "in", c_long, "in", c_short),
        _com_method(
            HRESULT,
            "FindWindowSW",
            "in",
            POINTER(VARIANT),
            "in",
            POINTER(VARIANT),
            "in",
            c_long,
            "out",
            POINTER(c_long),
            "in",
            c_long,
            "out",
            POINTER(POINTER(IDispatch)),
        ),
        _com_method(HRESULT, "OnCreated", "in", c_long, "in", POINTER(IUnknown)),
        _com_method(HRESULT, "ProcessAttachDetach", "in", c_short),
    ]


class IOleWindow(IUnknown):
    _iid_ = GUID("{00000114-0000-0000-C000-000000000046}")
    _methods_: ClassVar[list[Any]] = [
        _com_method(HRESULT, "GetWindow", "out", POINTER(c_void_p)),
        _com_method(HRESULT, "ContextSensitiveHelp", "in", c_int),
    ]


class IShellView(IOleWindow):
    _iid_ = GUID("{000214E3-0000-0000-C000-000000000046}")


class IShellBrowser(IOleWindow):
    _iid_ = GUID("{000214E2-0000-0000-C000-000000000046}")
    _methods_: ClassVar[list[Any]] = [
        _com_method(HRESULT, "InsertMenusSB", "in", c_void_p, "in", c_void_p),
        _com_method(HRESULT, "SetMenuSB", "in", c_void_p, "in", c_void_p, "in", c_void_p),
        _com_method(HRESULT, "RemoveMenusSB", "in", c_void_p),
        _com_method(HRESULT, "SetStatusTextSB", "in", c_wchar_p),
        _com_method(HRESULT, "EnableModelessSB", "in", c_int),
        _com_method(HRESULT, "TranslateAcceleratorSB", "in", c_void_p, "in", c_uint),
        _com_method(HRESULT, "BrowseObject", "in", c_void_p, "in", c_uint),
        _com_method(HRESULT, "GetViewStateStream", "in", c_ulong, "in", c_void_p),
        _com_method(HRESULT, "GetControlWindow", "in", c_uint, "out", POINTER(c_void_p)),
        _com_method(
            HRESULT,
            "SendControlMsg",
            "in",
            c_uint,
            "in",
            c_void_p,
            "in",
            c_void_p,
            "in",
            c_void_p,
        ),
        _com_method(HRESULT, "QueryActiveShellView", "out", POINTER(POINTER(IShellView))),
        _com_method(HRESULT, "OnViewWindowActive", "in", POINTER(IShellView)),
        _com_method(HRESULT, "SetToolbarItems", "in", c_void_p, "in", c_uint, "in", c_uint),
    ]


class IEnumIDList(IUnknown):
    _iid_ = GUID("{000214F2-0000-0000-C000-000000000046}")
    _methods_: ClassVar[list[Any]] = [
        _com_method(
            HRESULT,
            "Next",
            "in",
            c_ulong,
            "out",
            POINTER(c_void_p),
            "out",
            POINTER(c_ulong),
        ),
        _com_method(HRESULT, "Skip", "in", c_ulong),
        _com_method(HRESULT, "Reset"),
        _com_method(HRESULT, "Clone", "out", POINTER(c_void_p)),
    ]


class STRRET_UNION(Union):
    _fields_ = [("pOleStr", c_wchar_p), ("uOffset", c_uint), ("cStr", c_char * 260)]


class STRRET(Structure):
    _fields_ = [("uType", c_uint), ("u", STRRET_UNION)]


class IShellFolder(IUnknown):
    _iid_ = GUID("{000214E6-0000-0000-C000-000000000046}")
    _methods_: ClassVar[list[Any]] = [
        _com_method(
            HRESULT,
            "ParseDisplayName",
            "in",
            c_void_p,
            "in",
            c_void_p,
            "in",
            c_wchar_p,
            "in",
            c_void_p,
            "out",
            POINTER(c_void_p),
            "in",
            c_void_p,
        ),
        _com_method(
            HRESULT,
            "EnumObjects",
            "in",
            c_void_p,
            "in",
            c_ulong,
            "out",
            POINTER(POINTER(IEnumIDList)),
        ),
        _com_method(
            HRESULT,
            "BindToObject",
            "in",
            c_void_p,
            "in",
            c_void_p,
            "in",
            POINTER(GUID),
            "out",
            POINTER(POINTER(IUnknown)),
        ),
        _com_method(
            HRESULT,
            "BindToStorage",
            "in",
            c_void_p,
            "in",
            c_void_p,
            "in",
            POINTER(GUID),
            "out",
            POINTER(POINTER(IUnknown)),
        ),
        _com_method(HRESULT, "CompareIDs", "in", c_void_p, "in", c_void_p, "in", c_void_p),
        _com_method(
            HRESULT,
            "CreateViewObject",
            "in",
            c_void_p,
            "in",
            POINTER(GUID),
            "out",
            POINTER(POINTER(IUnknown)),
        ),
        _com_method(
            HRESULT,
            "GetAttributesOf",
            "in",
            c_uint,
            "in",
            POINTER(c_void_p),
            "in",
            c_void_p,
        ),
        _com_method(
            HRESULT,
            "GetUIObjectOf",
            "in",
            c_void_p,
            "in",
            c_uint,
            "in",
            POINTER(c_void_p),
            "in",
            POINTER(GUID),
            "in",
            c_void_p,
            "out",
            POINTER(POINTER(IUnknown)),
        ),
        _com_method(
            HRESULT,
            "GetDisplayNameOf",
            "in",
            c_void_p,
            "in",
            c_ulong,
            "out",
            POINTER(STRRET),
        ),
        _com_method(
            HRESULT,
            "SetNameOf",
            "in",
            c_void_p,
            "in",
            c_void_p,
            "in",
            c_wchar_p,
            "in",
            c_ulong,
            "out",
            POINTER(c_void_p),
        ),
    ]


class POINT(Structure):
    _fields_ = [("x", c_long), ("y", c_long)]


class IFolderView(IUnknown):
    _iid_ = GUID("{CDE725B0-CCC9-4519-917E-325D72FAB4CE}")
    _methods_: ClassVar[list[Any]] = [
        _com_method(HRESULT, "GetCurrentViewMode", "out", POINTER(c_uint)),
        _com_method(HRESULT, "SetCurrentViewMode", "in", c_uint),
        _com_method(
            HRESULT,
            "GetFolder",
            "in",
            POINTER(GUID),
            "out",
            POINTER(POINTER(IShellFolder)),
        ),
        _com_method(HRESULT, "Item", "in", c_int, "out", POINTER(c_void_p)),
        _com_method(HRESULT, "ItemCount", "in", c_uint, "out", POINTER(c_int)),
        _com_method(
            HRESULT,
            "Items",
            "in",
            c_uint,
            "in",
            POINTER(GUID),
            "out",
            POINTER(POINTER(IEnumIDList)),
        ),
        _com_method(HRESULT, "GetSelectionMarkedItem", "out", POINTER(c_int)),
        _com_method(HRESULT, "GetFocusedItem", "out", POINTER(c_int)),
        _com_method(HRESULT, "GetItemPosition", "in", c_void_p, "out", POINTER(POINT)),
        _com_method(HRESULT, "GetSpacing", "out", POINTER(POINT)),
        _com_method(HRESULT, "GetDefaultSpacing", "out", POINTER(POINT)),
        _com_method(HRESULT, "GetAutoArrange"),
        _com_method(HRESULT, "SelectItem", "in", c_int, "in", c_ulong),
        _com_method(
            HRESULT,
            "SelectAndPositionItems",
            "in",
            c_uint,
            "in",
            POINTER(c_void_p),
            "in",
            POINTER(POINT),
            "in",
            c_ulong,
        ),
    ]


class IFolderView2(IFolderView):
    _iid_ = GUID("{1AF3A467-214F-4298-908E-06B03E0B39F9}")
    _methods_: ClassVar[list[Any]] = [
        _com_method(HRESULT, "SetGroupBy", "in", c_void_p, "in", c_int),
        _com_method(
            HRESULT,
            "GetGroupBy",
            "out",
            POINTER(c_void_p),
            "out",
            POINTER(c_int),
        ),
        _com_method(
            HRESULT,
            "SetViewProperty",
            "in",
            c_void_p,
            "in",
            c_void_p,
            "in",
            c_void_p,
        ),
        _com_method(
            HRESULT,
            "GetViewProperty",
            "in",
            c_void_p,
            "in",
            c_void_p,
            "out",
            POINTER(c_void_p),
        ),
        _com_method(
            HRESULT,
            "SetTileViewProperties",
            "in",
            c_void_p,
            "in",
            c_wchar_p,
        ),
        _com_method(
            HRESULT,
            "SetExtendedTileViewProperties",
            "in",
            c_void_p,
            "in",
            c_wchar_p,
        ),
        _com_method(HRESULT, "SetText", "in", c_uint, "in", c_wchar_p),
        _com_method(HRESULT, "SetCurrentFolderFlags", "in", c_ulong, "in", c_ulong),
        _com_method(HRESULT, "GetCurrentFolderFlags", "out", POINTER(c_ulong)),
    ]


__all__ = [
    "CLSID_SHELL_WINDOWS",
    "IID_IUNKNOWN",
    "POINT",
    "SID_TOP_LEVEL_BROWSER",
    "STRRET",
    "IEnumIDList",
    "IFolderView",
    "IFolderView2",
    "IServiceProvider",
    "IShellBrowser",
    "IShellFolder",
    "IShellView",
    "IShellWindows",
]
