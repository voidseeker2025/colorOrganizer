"""Data models for deterministic color grouping."""

from __future__ import annotations

from dataclasses import dataclass

from desktop_color_organizer.color_analyzer import RGB, ColorProfile, Lab


@dataclass(frozen=True, slots=True)
class GroupingItem:
    """The stable identity and color profile of one groupable object."""

    key: str
    name: str
    profile: ColorProfile | None


@dataclass(frozen=True, slots=True)
class ColorGroup:
    """A stable, ordered collection of similarly colored items."""

    group_id: str
    label: str
    representative_rgb: RGB
    representative_lab: Lab
    representative_hex: str
    members: tuple[GroupingItem, ...]
    is_neutral: bool
    sort_key: tuple[float, float, float, str]


@dataclass(frozen=True, slots=True)
class GroupingResult:
    """Classified groups followed by items without an analyzable profile."""

    groups: tuple[ColorGroup, ...]
    unclassified: tuple[GroupingItem, ...]
