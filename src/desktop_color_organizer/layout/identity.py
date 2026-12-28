"""Stable identity helpers for associating scanned and Shell desktop items."""

from __future__ import annotations

import ntpath


def normalize_parsing_path(path: str) -> str:
    return ntpath.normcase(ntpath.normpath(path))
