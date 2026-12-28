from __future__ import annotations

import math

import numpy as np
import pytest
from skimage.color import rgb2lab

from desktop_color_organizer.color_analyzer import RGB, ColorProfile, Lab, PaletteColor
from desktop_color_organizer.grouping import (
    ColorGroupingEngine,
    GroupingItem,
    ciede2000_distance,
)


def make_profile(rgb: RGB) -> ColorProfile:
    lab_values = np.asarray(rgb2lab(np.asarray(rgb, dtype=np.float64) / 255.0))
    lab: Lab = tuple(float(value) for value in lab_values)
    hex_color = f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
    palette_color = PaletteColor(
        rgb=rgb,
        lab=lab,
        hex_color=hex_color,
        coverage=1.0,
    )
    return ColorProfile(
        dominant_rgb=rgb,
        dominant_lab=lab,
        dominant_hex=hex_color,
        palette=(palette_color,),
        is_neutral=math.hypot(lab[1], lab[2]) < 12.0,
        valid_pixel_count=64,
    )


def make_item(name: str, rgb: RGB | None, key: str | None = None) -> GroupingItem:
    return GroupingItem(
        key=key or name,
        name=name,
        profile=make_profile(rgb) if rgb is not None else None,
    )


def test_similar_colors_merge_and_distant_color_stays_separate() -> None:
    items = [
        make_item("Blue", (0, 0, 255)),
        make_item("Red B", (250, 5, 5)),
        make_item("Red A", (255, 0, 0)),
    ]

    result = ColorGroupingEngine(distance_threshold=8.0).group(items)

    assert len(result.groups) == 2
    red_group = next(group for group in result.groups if len(group.members) == 2)
    assert [member.name for member in red_group.members] == ["Red A", "Red B"]
    assert red_group.label == "Red"
    assert red_group.representative_rgb in {(255, 0, 0), (250, 5, 5)}
    assert any(len(group.members) == 1 for group in result.groups)


def test_threshold_controls_splitting_without_presetting_group_count() -> None:
    items = [make_item("Red", (255, 0, 0)), make_item("Blue", (0, 0, 255))]

    split = ColorGroupingEngine(distance_threshold=1.0).group(items)
    merged = ColorGroupingEngine(distance_threshold=1000.0).group(items)

    assert len(split.groups) == 2
    assert len(merged.groups) == 1
    assert len(merged.groups[0].members) == 2


def test_neutral_colors_are_binned_by_lightness() -> None:
    items = [
        make_item("White", (255, 255, 255)),
        make_item("Light", (160, 160, 160)),
        make_item("Black", (0, 0, 0)),
        make_item("Dark", (64, 64, 64)),
    ]

    result = ColorGroupingEngine().group(items)

    assert [group.label for group in result.groups] == [
        "Black",
        "Dark gray",
        "Light gray",
        "White",
    ]
    assert all(group.is_neutral for group in result.groups)


def test_neutral_and_chromatic_items_never_share_a_group() -> None:
    items = [make_item("Red", (255, 0, 0)), make_item("White", (255, 255, 255))]

    result = ColorGroupingEngine(distance_threshold=1000.0).group(items)

    assert len(result.groups) == 2
    assert [group.is_neutral for group in result.groups] == [False, True]


def test_unclassified_items_are_sorted_and_do_not_form_color_groups() -> None:
    items = [make_item("zeta", None), make_item("Alpha", None)]

    result = ColorGroupingEngine().group(items)

    assert result.groups == ()
    assert [item.name for item in result.unclassified] == ["Alpha", "zeta"]


def test_grouping_is_deterministic_regardless_of_input_order() -> None:
    items = [
        make_item("Green", (0, 255, 0)),
        make_item("Red similar", (250, 5, 5)),
        make_item("Blue", (0, 0, 255)),
        make_item("Red", (255, 0, 0)),
        make_item("Unknown", None),
    ]
    engine = ColorGroupingEngine(distance_threshold=8.0)

    forward = engine.group(items)
    reversed_result = engine.group(list(reversed(items)))

    assert reversed_result == forward
    assert all(group.group_id for group in forward.groups)


def test_chromatic_groups_are_ordered_by_lab_hue() -> None:
    items = [
        make_item("Blue", (0, 0, 255)),
        make_item("Green", (0, 255, 0)),
        make_item("Yellow", (255, 255, 0)),
        make_item("Red", (255, 0, 0)),
    ]

    result = ColorGroupingEngine(distance_threshold=1.0).group(items)

    assert [group.label for group in result.groups] == ["Red", "Yellow", "Green", "Blue"]


def test_empty_input_produces_empty_result() -> None:
    result = ColorGroupingEngine().group([])

    assert result.groups == ()
    assert result.unclassified == ()


def test_duplicate_stable_keys_are_rejected() -> None:
    items = [
        make_item("First", (255, 0, 0), key="same"),
        make_item("Second", (0, 0, 255), key="same"),
    ]

    with pytest.raises(ValueError, match="keys must be unique"):
        ColorGroupingEngine().group(items)


@pytest.mark.parametrize(
    "options",
    [
        {"distance_threshold": 0.0},
        {"distance_threshold": -1.0},
        {"linkage": "single"},
    ],
)
def test_invalid_configuration_is_rejected(options: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        ColorGroupingEngine(**options)  # type: ignore[arg-type]


def test_ciede2000_distance_is_zero_for_same_color_and_positive_for_different_colors() -> None:
    red = make_profile((255, 0, 0)).dominant_lab
    blue = make_profile((0, 0, 255)).dominant_lab

    assert ciede2000_distance(red, red) == pytest.approx(0.0)
    assert ciede2000_distance(red, blue) > 0.0
    assert ciede2000_distance(red, blue) == pytest.approx(ciede2000_distance(blue, red))
