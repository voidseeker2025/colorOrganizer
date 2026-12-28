from __future__ import annotations

import pytest
from PIL import Image

from desktop_color_organizer.color_analyzer import ColorAnalyzer, analyze_icon


def test_pure_color_profile_contains_rgb_lab_hex_and_full_coverage() -> None:
    image = Image.new("RGB", (8, 8), (255, 0, 0))

    profile = ColorAnalyzer().analyze(image)

    assert profile is not None
    assert profile.dominant_rgb == (255, 0, 0)
    assert profile.dominant_lab == pytest.approx((53.2408, 80.0925, 67.2032), abs=0.001)
    assert profile.dominant_hex == "#FF0000"
    assert profile.valid_pixel_count == 64
    assert profile.is_neutral is False
    assert len(profile.palette) == 1
    assert profile.palette[0].coverage == 1.0
    assert profile.secondary_palette == ()


@pytest.mark.parametrize("alpha", [0, 1, 15])
def test_transparent_and_low_alpha_images_cannot_be_analyzed(alpha: int) -> None:
    image = Image.new("RGBA", (8, 8), (255, 0, 0, alpha))

    assert ColorAnalyzer().analyze(image) is None


def test_zero_alpha_threshold_still_excludes_fully_transparent_pixels() -> None:
    image = Image.new("RGBA", (8, 8), (255, 0, 0, 0))

    assert ColorAnalyzer(alpha_threshold=0).analyze(image) is None


def test_near_empty_image_is_rejected_and_count_starts_at_threshold() -> None:
    image = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    for index in range(7):
        image.putpixel((index, 0), (20, 40, 60, 255))
    analyzer = ColorAnalyzer(min_valid_pixels=8)

    assert analyzer.analyze(image) is None

    image.putpixel((7, 0), (20, 40, 60, 255))
    profile = analyzer.analyze(image)

    assert profile is not None
    assert profile.valid_pixel_count == 8


def test_dominant_color_uses_pixel_coverage_and_secondary_palette() -> None:
    image = Image.new("RGBA", (32, 32), (255, 0, 0, 255))
    for y in range(32):
        for x in range(24, 32):
            image.putpixel((x, y), (0, 0, 255, 255))

    profile = ColorAnalyzer(palette_size=2).analyze(image)

    assert profile is not None
    assert profile.dominant_rgb == (255, 0, 0)
    assert profile.palette[0].coverage == pytest.approx(0.75)
    assert profile.secondary_palette[0].rgb == (0, 0, 255)
    assert profile.secondary_palette[0].coverage == pytest.approx(0.25)


def test_alpha_weights_affect_dominance_without_changing_valid_pixel_count() -> None:
    image = Image.new("RGBA", (4, 4))
    image.putdata([(255, 0, 0, 255)] * 8 + [(0, 0, 255, 64)] * 8)

    profile = ColorAnalyzer(palette_size=2).analyze(image)

    assert profile is not None
    assert profile.valid_pixel_count == 16
    assert profile.dominant_rgb == (255, 0, 0)
    expected_red_coverage = 1.0 / (1.0 + 64.0 / 255.0)
    assert profile.palette[0].coverage == pytest.approx(expected_red_coverage)
    assert profile.palette[1].coverage == pytest.approx(1.0 - expected_red_coverage)


@pytest.mark.parametrize(
    ("rgb", "expected"),
    [
        ((0, 0, 0), True),
        ((255, 255, 255), True),
        ((127, 127, 127), True),
        ((120, 125, 120), True),
        ((255, 0, 0), False),
    ],
)
def test_neutral_classification_uses_dominant_lab_chroma(
    rgb: tuple[int, int, int], expected: bool
) -> None:
    profile = ColorAnalyzer().analyze(Image.new("RGB", (8, 8), rgb))

    assert profile is not None
    assert profile.is_neutral is expected


def test_palette_is_capped_ordered_and_has_normalized_coverage() -> None:
    colors = [
        (255, 0, 0),
        (0, 255, 0),
        (0, 0, 255),
        (255, 255, 0),
        (255, 0, 255),
        (0, 255, 255),
    ]
    image = Image.new("RGB", (60, 10))
    for x in range(image.width):
        for y in range(image.height):
            image.putpixel((x, y), colors[x // 10])

    profile = ColorAnalyzer(palette_size=3).analyze(image)

    assert profile is not None
    assert len(profile.palette) == 3
    assert sum(color.coverage for color in profile.palette) == pytest.approx(1.0)
    coverages = [color.coverage for color in profile.palette]
    assert coverages == sorted(coverages, reverse=True)


def test_sampling_is_deterministic_and_preserves_original_valid_count() -> None:
    image = Image.new("RGBA", (64, 64))
    for y in range(image.height):
        for x in range(image.width):
            image.putpixel(
                (x, y),
                ((x * 17) % 256, (y * 29) % 256, ((x + y) * 11) % 256, 255),
            )
    analyzer = ColorAnalyzer(palette_size=3, max_samples=32)

    first = analyzer.analyze(image)
    second = analyzer.analyze(image)

    assert first is not None
    assert first == second
    assert first.valid_pixel_count == 4096


def test_convenience_entry_point_uses_default_analyzer() -> None:
    profile = analyze_icon(Image.new("RGBA", (8, 8), (0, 0, 255, 255)))

    assert profile is not None
    assert profile.dominant_hex == "#0000FF"


@pytest.mark.parametrize(
    "options",
    [
        {"palette_size": 0},
        {"alpha_threshold": -1},
        {"alpha_threshold": 256},
        {"min_valid_pixels": 0},
        {"max_samples": 0},
        {"neutral_chroma_threshold": -1.0},
    ],
)
def test_invalid_configuration_is_rejected(options: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        ColorAnalyzer(**options)  # type: ignore[arg-type]
