"""Calculate deterministic, collision-free desktop layouts without calling Windows."""

from __future__ import annotations

from dataclasses import dataclass

from desktop_color_organizer.grouping.models import GroupingItem, GroupingResult
from desktop_color_organizer.layout.identity import normalize_parsing_path
from desktop_color_organizer.layout.models import (
    DesktopShellItem,
    LayoutSnapshot,
    Point,
    Rect,
)

_DEFAULT_ORIGIN = Point(x=0, y=0)


@dataclass(frozen=True, slots=True)
class LayoutPlacement:
    item: DesktopShellItem
    group_id: str
    position: Point


@dataclass(frozen=True, slots=True)
class LayoutPlan:
    placements: tuple[LayoutPlacement, ...]
    unmatched: tuple[GroupingItem, ...]
    unplaceable: tuple[GroupingItem, ...]
    unchanged: tuple[DesktopShellItem, ...]

    @property
    def can_apply(self) -> bool:
        return not self.unplaceable


class LayoutPlanner:
    def __init__(
        self,
        *,
        columns_per_group: int = 1,
        group_gap: int = 1,
        origin: Point = _DEFAULT_ORIGIN,
    ) -> None:
        if columns_per_group <= 0:
            raise ValueError("Columns per group must be positive.")
        if group_gap < 0:
            raise ValueError("Group gap cannot be negative.")
        self._columns_per_group = columns_per_group
        self._group_gap = group_gap
        self._origin = origin

    def plan(
        self,
        grouping: GroupingResult,
        snapshot: LayoutSnapshot,
        bounds: Rect,
    ) -> LayoutPlan:
        spacing = snapshot.icon_spacing
        self._validate_grid(bounds, spacing)
        shell_items = self._shell_items_by_path(snapshot.items)
        matched_groups: list[tuple[str, list[tuple[GroupingItem, DesktopShellItem]]]] = []
        unmatched: list[GroupingItem] = []
        seen_paths: set[str] = set()

        for group in grouping.groups:
            matches: list[tuple[GroupingItem, DesktopShellItem]] = []
            for member in group.members:
                identity = normalize_parsing_path(member.key)
                if identity in seen_paths:
                    raise ValueError("Grouping item paths must be unique.")
                seen_paths.add(identity)
                candidates = shell_items.get(identity, [])
                if len(candidates) != 1:
                    unmatched.append(member)
                    continue
                matches.append((member, candidates[0]))
            matched_groups.append((group.group_id, matches))

        managed_pidls = {item.pidl for _, matches in matched_groups for _, item in matches}
        unchanged = tuple(item for item in snapshot.items if item.pidl not in managed_pidls)
        available = self._available_cells(bounds, spacing, unchanged)
        column_count, row_count = self._grid_dimensions(bounds, spacing)
        placements: list[LayoutPlacement] = []
        unplaceable: list[GroupingItem] = []
        next_column = 0

        for group_id, matches in matched_groups:
            if not matches:
                continue
            placed_count = 0
            used_columns: list[int] = []
            group_cells = [
                (next_column + column_offset, row)
                for column_offset in range(self._columns_per_group)
                for row in range(row_count)
            ]
            for column, row in group_cells:
                if placed_count == len(matches):
                    break
                if column >= column_count or (column, row) not in available:
                    continue
                member, item = matches[placed_count]
                placements.append(
                    LayoutPlacement(
                        item=item,
                        group_id=group_id,
                        position=self._cell_position(column, row, spacing),
                    )
                )
                available.remove((column, row))
                used_columns.append(column)
                placed_count += 1
            unplaceable.extend(member for member, _ in matches[placed_count:])
            if used_columns:
                next_column = max(used_columns) + 1 + self._group_gap
            else:
                next_column += self._columns_per_group + self._group_gap

        return LayoutPlan(
            placements=tuple(placements),
            unmatched=tuple(unmatched),
            unplaceable=tuple(unplaceable),
            unchanged=unchanged,
        )

    @staticmethod
    def _shell_items_by_path(
        items: tuple[DesktopShellItem, ...],
    ) -> dict[str, list[DesktopShellItem]]:
        result: dict[str, list[DesktopShellItem]] = {}
        for item in items:
            if item.is_shortcut:
                result.setdefault(normalize_parsing_path(item.parsing_path), []).append(item)
        return result

    def _validate_grid(self, bounds: Rect, spacing: Point) -> None:
        if bounds.right <= bounds.left or bounds.bottom <= bounds.top:
            raise ValueError("Layout bounds must have positive dimensions.")
        if spacing.x <= 0 or spacing.y <= 0:
            raise ValueError("Icon spacing must be positive.")
        if not (
            bounds.left <= self._origin.x < bounds.right
            and bounds.top <= self._origin.y < bounds.bottom
        ):
            raise ValueError("Grid origin must be inside the layout bounds.")

    def _grid_dimensions(self, bounds: Rect, spacing: Point) -> tuple[int, int]:
        return (
            (bounds.right - self._origin.x) // spacing.x,
            (bounds.bottom - self._origin.y) // spacing.y,
        )

    def _available_cells(
        self,
        bounds: Rect,
        spacing: Point,
        unchanged: tuple[DesktopShellItem, ...],
    ) -> set[tuple[int, int]]:
        column_count, row_count = self._grid_dimensions(bounds, spacing)
        cells = {(column, row) for column in range(column_count) for row in range(row_count)}
        for item in unchanged:
            item_left = item.position.x
            item_top = item.position.y
            item_right = item_left + spacing.x
            item_bottom = item_top + spacing.y
            for column, row in tuple(cells):
                position = self._cell_position(column, row, spacing)
                if (
                    position.x < item_right
                    and position.x + spacing.x > item_left
                    and position.y < item_bottom
                    and position.y + spacing.y > item_top
                ):
                    cells.remove((column, row))
        return cells

    def _cell_position(self, column: int, row: int, spacing: Point) -> Point:
        return Point(
            x=self._origin.x + column * spacing.x,
            y=self._origin.y + row * spacing.y,
        )
