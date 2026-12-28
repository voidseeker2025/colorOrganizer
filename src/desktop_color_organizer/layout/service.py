"""Restore desktop snapshots with fresh identity matching and failure recovery."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from desktop_color_organizer.layout.identity import normalize_parsing_path
from desktop_color_organizer.layout.models import (
    DesktopShellItem,
    ItemPosition,
    LayoutSnapshot,
    Point,
)
from desktop_color_organizer.layout.snapshot import save_snapshot

RESTORABLE_VIEW_FLAGS = 0x5


class DesktopLayoutAdapter(Protocol):
    def capture(self) -> LayoutSnapshot: ...

    def set_positions(self, positions: tuple[ItemPosition, ...]) -> None: ...

    def set_view_flags(self, mask: int, flags: int) -> None: ...


@dataclass(frozen=True, slots=True)
class PositionMismatch:
    item: DesktopShellItem
    expected: Point
    actual: Point | None


@dataclass(frozen=True, slots=True)
class RestoreResult:
    restored: tuple[DesktopShellItem, ...] = ()
    missing: tuple[DesktopShellItem, ...] = ()
    ambiguous: tuple[DesktopShellItem, ...] = ()
    mismatches: tuple[PositionMismatch, ...] = ()
    error: str | None = None
    rollback_attempted: bool = False
    rollback_succeeded: bool | None = None
    rollback_error: str | None = None

    @property
    def success(self) -> bool:
        return self.error is None and not self.mismatches


@dataclass(frozen=True, slots=True)
class _IdentityMatch:
    pairs: tuple[tuple[DesktopShellItem, DesktopShellItem], ...]
    missing: tuple[DesktopShellItem, ...]
    ambiguous: tuple[DesktopShellItem, ...]


class LayoutService:
    def __init__(self, adapter: DesktopLayoutAdapter, *, position_tolerance: int = 0) -> None:
        if position_tolerance < 0:
            raise ValueError("Position tolerance cannot be negative.")
        self._adapter = adapter
        self._position_tolerance = position_tolerance

    def restore(self, snapshot: LayoutSnapshot, recovery_path: Path | str) -> RestoreResult:
        try:
            before = self._adapter.capture()
        except Exception as exc:
            return RestoreResult(error=f"Cannot capture the current desktop layout: {exc}")

        if before.display != snapshot.display:
            return RestoreResult(
                error="Display topology has changed; restore was cancelled before any changes."
            )

        match = _match_snapshot(snapshot.items, before.items)
        positions = tuple(
            ItemPosition(pidl=current.pidl, position=saved.position)
            for saved, current in match.pairs
            if saved.position != current.position
        )
        target_flags = snapshot.folder_flags & RESTORABLE_VIEW_FLAGS
        flags_changed = (before.folder_flags & RESTORABLE_VIEW_FLAGS) != target_flags
        restored_items = tuple(saved for saved, _ in match.pairs)
        if not positions and not flags_changed:
            return RestoreResult(
                restored=restored_items,
                missing=match.missing,
                ambiguous=match.ambiguous,
            )

        try:
            save_snapshot(before, recovery_path)
        except Exception as exc:
            return RestoreResult(
                missing=match.missing,
                ambiguous=match.ambiguous,
                error=f"Cannot save the recovery snapshot; restore was cancelled: {exc}",
            )

        mismatches: tuple[PositionMismatch, ...] = ()
        flags_touched = False
        try:
            if positions:
                self._adapter.set_positions(positions)
            if flags_changed:
                flags_touched = True
                self._adapter.set_view_flags(RESTORABLE_VIEW_FLAGS, target_flags)
            after = self._adapter.capture()
            if after.display != snapshot.display:
                raise RuntimeError("Display topology changed during restore.")
            mismatches = self._position_mismatches(match.pairs, after.items)
            actual_flags = after.folder_flags & RESTORABLE_VIEW_FLAGS
            if mismatches or actual_flags != target_flags:
                details = []
                if mismatches:
                    details.append(f"{len(mismatches)} item positions did not verify")
                if actual_flags != target_flags:
                    details.append("desktop view flags did not verify")
                raise RuntimeError("; ".join(details))
            return RestoreResult(
                restored=restored_items,
                missing=match.missing,
                ambiguous=match.ambiguous,
            )
        except Exception as exc:
            rollback_succeeded, rollback_error = self._rollback(before, flags_touched)
            return RestoreResult(
                missing=match.missing,
                ambiguous=match.ambiguous,
                mismatches=mismatches,
                error=f"Restore failed: {exc}",
                rollback_attempted=True,
                rollback_succeeded=rollback_succeeded,
                rollback_error=rollback_error,
            )

    def _rollback(self, before: LayoutSnapshot, restore_flags: bool) -> tuple[bool, str | None]:
        try:
            self._adapter.set_positions(
                tuple(ItemPosition(pidl=item.pidl, position=item.position) for item in before.items)
            )
            if restore_flags:
                self._adapter.set_view_flags(
                    RESTORABLE_VIEW_FLAGS,
                    before.folder_flags & RESTORABLE_VIEW_FLAGS,
                )
            after = self._adapter.capture()
            mismatches = _snapshot_mismatches(before, after, self._position_tolerance)
            flags_match = not restore_flags or (
                after.folder_flags & RESTORABLE_VIEW_FLAGS
                == before.folder_flags & RESTORABLE_VIEW_FLAGS
            )
            if mismatches or not flags_match or after.display != before.display:
                return False, "Rollback read-back verification failed."
            return True, None
        except Exception as exc:
            return False, str(exc)

    def _position_mismatches(
        self,
        pairs: tuple[tuple[DesktopShellItem, DesktopShellItem], ...],
        current_items: tuple[DesktopShellItem, ...],
    ) -> tuple[PositionMismatch, ...]:
        mismatches: list[PositionMismatch] = []
        for saved, current in pairs:
            actual_item = _find_current_item(current, current_items)
            actual = actual_item.position if actual_item is not None else None
            if actual is None or not self._positions_equal(saved.position, actual):
                mismatches.append(
                    PositionMismatch(item=saved, expected=saved.position, actual=actual)
                )
        return tuple(mismatches)

    def _positions_equal(self, expected: Point, actual: Point) -> bool:
        return (
            abs(expected.x - actual.x) <= self._position_tolerance
            and abs(expected.y - actual.y) <= self._position_tolerance
        )


def _match_snapshot(
    saved_items: tuple[DesktopShellItem, ...],
    current_items: tuple[DesktopShellItem, ...],
) -> _IdentityMatch:
    pairs: list[tuple[DesktopShellItem, DesktopShellItem]] = []
    missing: list[DesktopShellItem] = []
    ambiguous: list[DesktopShellItem] = []
    used_pidls: set[bytes] = set()
    for saved in saved_items:
        current = _find_current_item(saved, current_items, used_pidls)
        if current is None:
            if _has_identity(saved, current_items):
                ambiguous.append(saved)
            else:
                missing.append(saved)
            continue
        pairs.append((saved, current))
        used_pidls.add(current.pidl)
    return _IdentityMatch(
        pairs=tuple(pairs),
        missing=tuple(missing),
        ambiguous=tuple(ambiguous),
    )


def _find_current_item(
    saved: DesktopShellItem,
    current_items: tuple[DesktopShellItem, ...],
    excluded_pidls: frozenset[bytes] | set[bytes] = frozenset(),
) -> DesktopShellItem | None:
    pidl_matches = [
        item
        for item in current_items
        if item.pidl == saved.pidl and item.pidl not in excluded_pidls
    ]
    if len(pidl_matches) == 1:
        return pidl_matches[0]
    path = normalize_parsing_path(saved.parsing_path)
    path_matches = [
        item
        for item in current_items
        if normalize_parsing_path(item.parsing_path) == path and item.pidl not in excluded_pidls
    ]
    return path_matches[0] if len(path_matches) == 1 else None


def _has_identity(
    saved: DesktopShellItem,
    current_items: tuple[DesktopShellItem, ...],
) -> bool:
    path = normalize_parsing_path(saved.parsing_path)
    return any(
        item.pidl == saved.pidl or normalize_parsing_path(item.parsing_path) == path
        for item in current_items
    )


def _snapshot_mismatches(
    expected: LayoutSnapshot,
    actual: LayoutSnapshot,
    tolerance: int,
) -> tuple[PositionMismatch, ...]:
    mismatches: list[PositionMismatch] = []
    for expected_item in expected.items:
        actual_item = _find_current_item(expected_item, actual.items)
        actual_position = actual_item.position if actual_item is not None else None
        if actual_position is None or (
            abs(expected_item.position.x - actual_position.x) > tolerance
            or abs(expected_item.position.y - actual_position.y) > tolerance
        ):
            mismatches.append(
                PositionMismatch(
                    item=expected_item,
                    expected=expected_item.position,
                    actual=actual_position,
                )
            )
    return tuple(mismatches)
