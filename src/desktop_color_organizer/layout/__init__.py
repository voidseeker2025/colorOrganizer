"""Desktop layout snapshots, pure planning, and snapshot restoration."""

from desktop_color_organizer.layout.planner import (
    LayoutPlacement,
    LayoutPlan,
    LayoutPlanner,
)
from desktop_color_organizer.layout.service import (
    LayoutService,
    PositionMismatch,
    RestoreResult,
)

__all__ = [
    "LayoutPlacement",
    "LayoutPlan",
    "LayoutPlanner",
    "LayoutService",
    "PositionMismatch",
    "RestoreResult",
]
