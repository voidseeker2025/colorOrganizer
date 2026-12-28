from __future__ import annotations

from datetime import UTC, datetime

import pytest

from desktop_color_organizer.grouping import ColorGroup, GroupingItem, GroupingResult
from desktop_color_organizer.layout import LayoutPlan, LayoutPlanner
from desktop_color_organizer.layout.models import (
    DesktopShellItem,
    DisplayTopology,
    LayoutSnapshot,
    Point,
    Rect,
)

_DEFAULT_SPACING = Point(x=100, y=100)


def make_member(name: str, path: str | None = None) -> GroupingItem:
    return GroupingItem(
        key=path or rf"C:\Users\Public\Desktop\{name}.lnk",
        name=name,
        profile=None,
    )


def make_group(group_id: str, *members: GroupingItem) -> ColorGroup:
    return ColorGroup(
        group_id=group_id,
        label=group_id.title(),
        representative_rgb=(255, 0, 0),
        representative_lab=(50.0, 0.0, 0.0),
        representative_hex="#FF0000",
        members=members,
        is_neutral=False,
        sort_key=(0.0, 0.0, 50.0, group_id),
    )


def make_shell_item(member: GroupingItem, *, pidl: bytes | None = None) -> DesktopShellItem:
    return DesktopShellItem(
        name=member.name,
        parsing_path=member.key,
        pidl=pidl or member.key.encode("utf-8"),
        position=Point(x=0, y=0),
        is_shortcut=True,
    )


def make_snapshot(
    items: tuple[DesktopShellItem, ...], spacing: Point = _DEFAULT_SPACING
) -> LayoutSnapshot:
    return LayoutSnapshot(
        version=1,
        created_at=datetime(2026, 12, 29, tzinfo=UTC),
        items=items,
        folder_flags=0,
        icon_spacing=spacing,
        display=DisplayTopology(
            virtual_screen=Rect(left=0, top=0, right=500, bottom=500),
            monitors=(),
        ),
    )


def positions(result: LayoutPlan) -> list[Point]:
    return [placement.position for placement in result.placements]


def test_single_group_is_ordered_top_to_bottom() -> None:
    members = [make_member(name) for name in ("A", "B", "C")]
    snapshot = make_snapshot(tuple(make_shell_item(member) for member in members))

    plan = LayoutPlanner().plan(
        GroupingResult(groups=(make_group("red", *members),), unclassified=()),
        snapshot,
        Rect(left=0, top=0, right=200, bottom=300),
    )

    assert positions(plan) == [Point(x=0, y=0), Point(x=0, y=100), Point(x=0, y=200)]
    assert [placement.item.name for placement in plan.placements] == ["A", "B", "C"]
    assert plan.can_apply
    assert plan.unmatched == ()
    assert plan.unplaceable == ()


def test_each_group_starts_after_the_configured_column_gap() -> None:
    red = [make_member("A"), make_member("B")]
    blue = [make_member("C")]
    snapshot = make_snapshot(tuple(make_shell_item(member) for member in [*red, *blue]))

    plan = LayoutPlanner(columns_per_group=1, group_gap=1).plan(
        GroupingResult(
            groups=(make_group("red", *red), make_group("blue", *blue)),
            unclassified=(),
        ),
        snapshot,
        Rect(left=0, top=0, right=300, bottom=200),
    )

    assert positions(plan) == [
        Point(x=0, y=0),
        Point(x=0, y=100),
        Point(x=200, y=0),
    ]
    assert plan.placements[-1].group_id == "blue"


def test_group_can_use_multiple_columns_before_the_next_group() -> None:
    red = [make_member(name) for name in ("A", "B", "C", "D")]
    blue = [make_member("E")]
    snapshot = make_snapshot(tuple(make_shell_item(member) for member in [*red, *blue]))

    plan = LayoutPlanner(columns_per_group=2, group_gap=1).plan(
        GroupingResult(
            groups=(make_group("red", *red), make_group("blue", *blue)),
            unclassified=(),
        ),
        snapshot,
        Rect(left=0, top=0, right=400, bottom=200),
    )

    assert positions(plan) == [
        Point(x=0, y=0),
        Point(x=0, y=100),
        Point(x=100, y=0),
        Point(x=100, y=100),
        Point(x=300, y=0),
    ]


def test_unmanaged_and_unclassified_items_avoid_new_placements() -> None:
    members = [make_member(name) for name in ("A", "B", "C")]
    unclassified = make_member("Unknown")
    system = DesktopShellItem(
        name="Recycle Bin",
        parsing_path="::{645FF040-5081-101B-9F08-00AA002F954E}",
        pidl=b"system",
        position=Point(x=0, y=0),
        is_shortcut=False,
    )
    unknown_shell = make_shell_item(unclassified)
    unknown_shell = DesktopShellItem(
        name=unknown_shell.name,
        parsing_path=unknown_shell.parsing_path,
        pidl=unknown_shell.pidl,
        position=Point(x=0, y=100),
        is_shortcut=True,
    )
    snapshot = make_snapshot(
        (system, unknown_shell, *(make_shell_item(member) for member in members))
    )

    plan = LayoutPlanner(columns_per_group=2).plan(
        GroupingResult(groups=(make_group("red", *members),), unclassified=(unclassified,)),
        snapshot,
        Rect(left=0, top=0, right=200, bottom=300),
    )

    assert positions(plan) == [
        Point(x=0, y=200),
        Point(x=100, y=0),
        Point(x=100, y=100),
    ]
    assert plan.unchanged == (system, unknown_shell)


def test_non_aligned_unmanaged_item_reserves_every_intersecting_cell() -> None:
    member = make_member("A")
    system = DesktopShellItem(
        name="System",
        parsing_path="::{20D04FE0-3AEA-1069-A2D8-08002B30309D}",
        pidl=b"system",
        position=Point(x=50, y=50),
        is_shortcut=False,
    )

    plan = LayoutPlanner(columns_per_group=2).plan(
        GroupingResult(groups=(make_group("red", member),), unclassified=()),
        make_snapshot((system, make_shell_item(member))),
        Rect(left=0, top=0, right=200, bottom=300),
    )

    assert positions(plan) == [Point(x=0, y=200)]


def test_missing_or_ambiguous_shell_identities_are_not_moved() -> None:
    present = make_member("Present")
    missing = make_member("Missing")
    ambiguous = make_member("Ambiguous")
    duplicate_path = ambiguous.key
    duplicate_shells = (
        make_shell_item(ambiguous, pidl=b"first"),
        DesktopShellItem(
            name="Same display name",
            parsing_path=duplicate_path,
            pidl=b"second",
            position=Point(x=100, y=0),
            is_shortcut=True,
        ),
    )

    plan = LayoutPlanner().plan(
        GroupingResult(
            groups=(make_group("red", present, missing, ambiguous),),
            unclassified=(),
        ),
        make_snapshot((make_shell_item(present), *duplicate_shells)),
        Rect(left=0, top=0, right=200, bottom=200),
    )

    assert [placement.item.name for placement in plan.placements] == ["Present"]
    assert plan.unmatched == (missing, ambiguous)
    assert plan.unchanged == duplicate_shells
    assert plan.can_apply


def test_same_display_name_on_user_and_public_desktops_uses_full_path() -> None:
    public = make_member("Tool")
    user = make_member("Tool", r"C:\Users\Lenovo\Desktop\Tool.lnk")

    plan = LayoutPlanner().plan(
        GroupingResult(groups=(make_group("red", public, user),), unclassified=()),
        make_snapshot((make_shell_item(public), make_shell_item(user))),
        Rect(left=0, top=0, right=100, bottom=200),
    )

    assert [placement.item.parsing_path for placement in plan.placements] == [
        public.key,
        user.key,
    ]
    assert plan.unmatched == ()


def test_path_matching_is_case_insensitive_and_normalizes_separators() -> None:
    member = make_member("Tool", "C:/USERS/PUBLIC/Desktop/./Tool.LNK")
    shell_item = make_shell_item(make_member("Tool"))

    plan = LayoutPlanner().plan(
        GroupingResult(groups=(make_group("red", member),), unclassified=()),
        make_snapshot((shell_item,)),
        Rect(left=0, top=0, right=100, bottom=100),
    )

    assert len(plan.placements) == 1
    assert plan.placements[0].item is shell_item
    assert plan.unmatched == ()


def test_capacity_shortage_is_reported_and_makes_plan_unavailable_for_apply() -> None:
    members = [make_member(name) for name in ("A", "B", "C", "D")]
    plan = LayoutPlanner().plan(
        GroupingResult(groups=(make_group("red", *members),), unclassified=()),
        make_snapshot(tuple(make_shell_item(member) for member in members)),
        Rect(left=0, top=0, right=100, bottom=300),
    )

    assert len(plan.placements) == 3
    assert plan.unplaceable == (members[-1],)
    assert not plan.can_apply
    assert len(set(positions(plan))) == 3


def test_negative_coordinates_are_supported_for_secondary_monitor_bounds() -> None:
    member = make_member("A")

    plan = LayoutPlanner(origin=Point(x=-200, y=-100)).plan(
        GroupingResult(groups=(make_group("red", member),), unclassified=()),
        make_snapshot((make_shell_item(member),)),
        Rect(left=-200, top=-100, right=0, bottom=100),
    )

    assert positions(plan) == [Point(x=-200, y=-100)]


def test_duplicate_normalized_grouping_paths_are_rejected() -> None:
    first = make_member("First", r"C:\Users\Public\Desktop\Tool.lnk")
    second = make_member("Second", "c:/users/public/desktop/TOOL.LNK")
    grouping = GroupingResult(
        groups=(make_group("red", first), make_group("blue", second)),
        unclassified=(),
    )

    with pytest.raises(ValueError, match="paths must be unique"):
        LayoutPlanner().plan(
            grouping,
            make_snapshot(()),
            Rect(left=0, top=0, right=100, bottom=100),
        )


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"columns_per_group": 0}, "Columns per group"),
        ({"group_gap": -1}, "Group gap"),
    ],
)
def test_invalid_planner_options_are_rejected(options: dict[str, int], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        LayoutPlanner(**options)


@pytest.mark.parametrize(
    ("bounds", "spacing", "origin", "message"),
    [
        (Rect(left=0, top=0, right=0, bottom=100), Point(100, 100), Point(0, 0), "bounds"),
        (Rect(left=0, top=0, right=100, bottom=100), Point(0, 100), Point(0, 0), "spacing"),
        (
            Rect(left=0, top=0, right=100, bottom=100),
            Point(100, 100),
            Point(100, 0),
            "origin",
        ),
    ],
)
def test_invalid_grid_constraints_are_rejected(
    bounds: Rect, spacing: Point, origin: Point, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        LayoutPlanner(origin=origin).plan(
            GroupingResult(groups=(), unclassified=()),
            make_snapshot((), spacing=spacing),
            bounds,
        )
