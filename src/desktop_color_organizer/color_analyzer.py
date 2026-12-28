"""Analyze the dominant colors of RGBA icon images."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from PIL import Image
from skimage.color import rgb2lab
from sklearn.cluster import KMeans

RGB = tuple[int, int, int]
Lab = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class PaletteColor:
    """One palette entry, ordered by alpha-weighted pixel coverage."""

    rgb: RGB
    lab: Lab
    hex_color: str
    coverage: float


@dataclass(frozen=True, slots=True)
class ColorProfile:
    """The dominant color and supporting palette extracted from an icon."""

    dominant_rgb: RGB
    dominant_lab: Lab
    dominant_hex: str
    palette: tuple[PaletteColor, ...]
    is_neutral: bool
    valid_pixel_count: int

    @property
    def secondary_palette(self) -> tuple[PaletteColor, ...]:
        return self.palette[1:]


class ColorAnalyzer:
    """Extract a deterministic, alpha-weighted color profile from an image."""

    def __init__(
        self,
        palette_size: int = 5,
        alpha_threshold: int = 16,
        min_valid_pixels: int = 8,
        max_samples: int = 4096,
        neutral_chroma_threshold: float = 12.0,
    ) -> None:
        if palette_size <= 0:
            raise ValueError("Palette size must be positive.")
        if not 0 <= alpha_threshold <= 255:
            raise ValueError("Alpha threshold must be between 0 and 255.")
        if min_valid_pixels <= 0:
            raise ValueError("Minimum valid pixel count must be positive.")
        if max_samples <= 0:
            raise ValueError("Maximum sample count must be positive.")
        if neutral_chroma_threshold < 0:
            raise ValueError("Neutral chroma threshold cannot be negative.")

        self._palette_size = palette_size
        self._alpha_threshold = alpha_threshold
        self._min_valid_pixels = min_valid_pixels
        self._max_samples = max_samples
        self._neutral_chroma_threshold = neutral_chroma_threshold

    def analyze(self, image: Image.Image) -> ColorProfile | None:
        """Return a color profile, or None when too few visible pixels are available."""

        rgb, weights, valid_pixel_count = self._valid_pixels(image)
        if valid_pixel_count < self._min_valid_pixels:
            return None

        if valid_pixel_count > self._max_samples:
            generator = np.random.default_rng(0)
            sample_indices = generator.choice(
                valid_pixel_count, size=self._max_samples, replace=False
            )
            sample_indices.sort()
            rgb = rgb[sample_indices]
            weights = weights[sample_indices]

        unique_colors = np.unique(rgb, axis=0)
        cluster_count = min(self._palette_size, len(unique_colors))
        if cluster_count == 1 and len(unique_colors) == 1:
            centers = unique_colors.astype(np.float64)
            labels = np.zeros(len(rgb), dtype=np.int64)
        else:
            clusterer = KMeans(n_clusters=cluster_count, random_state=0, n_init=10)
            clusterer.fit(rgb, sample_weight=weights)
            centers = np.asarray(clusterer.cluster_centers_, dtype=np.float64)
            labels = np.asarray(clusterer.labels_, dtype=np.int64)

        cluster_weights = np.bincount(labels, weights=weights, minlength=cluster_count)
        total_weight = float(cluster_weights.sum())
        if total_weight <= 0:
            return None

        rgb_values = np.rint(centers).clip(0, 255).astype(np.uint8)
        lab_values = np.asarray(rgb2lab(rgb_values.astype(np.float64) / 255.0), dtype=np.float64)
        palette = tuple(
            PaletteColor(
                rgb=self._rgb(rgb_values[index]),
                lab=self._lab(lab_values[index]),
                hex_color=self._hex(self._rgb(rgb_values[index])),
                coverage=float(cluster_weights[index] / total_weight),
            )
            for index in range(cluster_count)
        )
        palette = tuple(sorted(palette, key=lambda color: (-color.coverage, color.rgb)))
        dominant = palette[0]
        is_neutral = math.hypot(dominant.lab[1], dominant.lab[2]) < self._neutral_chroma_threshold

        return ColorProfile(
            dominant_rgb=dominant.rgb,
            dominant_lab=dominant.lab,
            dominant_hex=dominant.hex_color,
            palette=palette,
            is_neutral=is_neutral,
            valid_pixel_count=valid_pixel_count,
        )

    def _valid_pixels(
        self, image: Image.Image
    ) -> tuple[NDArray[np.float64], NDArray[np.float64], int]:
        rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8).reshape(-1, 4)
        alpha = rgba[:, 3]
        visible = (alpha > 0) & (alpha >= self._alpha_threshold)
        valid_pixel_count = int(np.count_nonzero(visible))
        rgb = rgba[visible, :3].astype(np.float64)
        weights = alpha[visible].astype(np.float64) / 255.0
        return rgb, weights, valid_pixel_count

    @staticmethod
    def _rgb(values: NDArray[np.uint8]) -> RGB:
        return int(values[0]), int(values[1]), int(values[2])

    @staticmethod
    def _lab(values: NDArray[np.float64]) -> Lab:
        return float(values[0]), float(values[1]), float(values[2])

    @staticmethod
    def _hex(rgb: RGB) -> str:
        return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def analyze_icon(image: Image.Image) -> ColorProfile | None:
    """Convenience entry point using the default color-analysis settings."""

    return ColorAnalyzer().analyze(image)
