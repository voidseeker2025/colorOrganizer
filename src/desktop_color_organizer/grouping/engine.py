"""Group dominant icon colors using CIEDE2000 and agglomerative clustering."""

from __future__ import annotations

import colorsys
import hashlib
import math
from collections import defaultdict
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray
from skimage.color import deltaE_ciede2000
from sklearn.cluster import AgglomerativeClustering

from desktop_color_organizer.color_analyzer import RGB, Lab
from desktop_color_organizer.grouping.models import ColorGroup, GroupingItem, GroupingResult


def ciede2000_distance(first: Lab, second: Lab) -> float:
    values = np.asarray([first, second], dtype=np.float64)
    distance = deltaE_ciede2000(values[:1], values[1:])  # type: ignore[no-untyped-call]
    return float(np.asarray(distance, dtype=np.float64)[0])


class ColorGroupingEngine:
    """Build deterministic groups without prescribing a cluster count."""

    def __init__(self, distance_threshold: float = 12.0, linkage: str = "average") -> None:
        if distance_threshold <= 0:
            raise ValueError("Distance threshold must be positive.")
        if linkage not in {"average", "complete"}:
            raise ValueError("Linkage must be 'average' or 'complete'.")
        self._distance_threshold = distance_threshold
        self._linkage = linkage

    def group(self, items: Sequence[GroupingItem]) -> GroupingResult:
        ordered = sorted(items, key=lambda item: (item.key.casefold(), item.key))
        keys = [item.key for item in ordered]
        if len(set(keys)) != len(keys):
            raise ValueError("Grouping item keys must be unique.")

        unclassified = tuple(
            sorted(
                (item for item in ordered if item.profile is None),
                key=lambda item: (item.name.casefold(), item.key),
            )
        )
        chromatic = [
            item for item in ordered if item.profile is not None and not item.profile.is_neutral
        ]
        neutral = [item for item in ordered if item.profile is not None and item.profile.is_neutral]

        groups: list[ColorGroup] = []
        if chromatic:
            labels = self._chromatic_labels(chromatic)
            clustered: dict[int, list[GroupingItem]] = defaultdict(list)
            for item, label in zip(chromatic, labels, strict=True):
                clustered[int(label)].append(item)
            groups.extend(
                self._make_group(members, is_neutral=False) for members in clustered.values()
            )

        neutral_bins: dict[int, list[GroupingItem]] = defaultdict(list)
        for item in neutral:
            neutral_bins[self._neutral_bin(self._lab(item))].append(item)
        groups.extend(
            self._make_group(neutral_bins[bin_number], is_neutral=True)
            for bin_number in sorted(neutral_bins)
        )

        return GroupingResult(
            groups=tuple(sorted(groups, key=lambda group: group.sort_key)),
            unclassified=unclassified,
        )

    def _chromatic_labels(self, items: list[GroupingItem]) -> NDArray[np.int64]:
        if len(items) == 1:
            return np.zeros(1, dtype=np.int64)
        distances = self._distance_matrix([self._lab(item) for item in items])
        clusterer = AgglomerativeClustering(
            n_clusters=None,
            metric="precomputed",
            linkage=self._linkage,
            distance_threshold=self._distance_threshold,
        )
        return np.asarray(clusterer.fit_predict(distances), dtype=np.int64)

    def _make_group(self, members: list[GroupingItem], is_neutral: bool) -> ColorGroup:
        ordered_by_key = sorted(members, key=lambda item: (item.key.casefold(), item.key))
        representative = self._medoid(ordered_by_key)
        profile = representative.profile
        assert profile is not None
        lab = profile.dominant_lab

        if is_neutral:
            neutral_bin = self._neutral_bin(lab)
            label = ("Black", "Dark gray", "Light gray", "White")[neutral_bin]
            category = 1.0
            primary_order = float(neutral_bin)
        else:
            hue = math.degrees(math.atan2(lab[2], lab[1])) % 360.0
            label = self._hue_label(profile.dominant_rgb)
            category = 0.0
            primary_order = hue

        first_key = ordered_by_key[0].key
        identity = "\0".join(item.key for item in ordered_by_key).encode("utf-8")
        digest = hashlib.sha256(identity).hexdigest()[:12]
        ordered_members = tuple(sorted(members, key=lambda item: (item.name.casefold(), item.key)))
        return ColorGroup(
            group_id=f"{label.lower().replace(' ', '-')}-{digest}",
            label=label,
            representative_rgb=profile.dominant_rgb,
            representative_lab=lab,
            representative_hex=profile.dominant_hex,
            members=ordered_members,
            is_neutral=is_neutral,
            sort_key=(category, primary_order, lab[0], first_key),
        )

    def _medoid(self, members: list[GroupingItem]) -> GroupingItem:
        if len(members) == 1:
            return members[0]
        distances = self._distance_matrix([self._lab(item) for item in members])
        mean_distances = distances.mean(axis=1)
        return min(
            enumerate(members),
            key=lambda pair: (
                float(mean_distances[pair[0]]),
                pair[1].key.casefold(),
                pair[1].key,
            ),
        )[1]

    @staticmethod
    def _distance_matrix(labs: list[Lab]) -> NDArray[np.float64]:
        values = np.asarray(labs, dtype=np.float64)
        distances = np.asarray(
            deltaE_ciede2000(  # type: ignore[no-untyped-call]
                values[:, np.newaxis, :], values[np.newaxis, :, :]
            ),
            dtype=np.float64,
        )
        distances = (distances + distances.T) / 2.0
        np.fill_diagonal(distances, 0.0)
        return distances

    @staticmethod
    def _lab(item: GroupingItem) -> Lab:
        assert item.profile is not None
        return item.profile.dominant_lab

    @staticmethod
    def _neutral_bin(lab: Lab) -> int:
        if lab[0] < 20.0:
            return 0
        if lab[0] < 45.0:
            return 1
        if lab[0] < 75.0:
            return 2
        return 3

    @staticmethod
    def _hue_label(rgb: RGB) -> str:
        normalized = tuple(channel / 255.0 for channel in rgb)
        hue = colorsys.rgb_to_hsv(*normalized)[0] * 360.0
        boundaries = (
            (15.0, "Red"),
            (45.0, "Orange"),
            (75.0, "Yellow"),
            (165.0, "Green"),
            (195.0, "Cyan"),
            (255.0, "Blue"),
            (285.0, "Purple"),
            (345.0, "Magenta"),
            (360.0, "Red"),
        )
        for upper_bound, label in boundaries:
            if hue < upper_bound:
                return label
        return "Red"
