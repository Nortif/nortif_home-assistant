"""The brand images Home Assistant serves from the integration's own brand folder."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

BRAND = Path(__file__).parent.parent / "custom_components" / "nortif" / "brand"


def png_size(path: Path) -> tuple[int, int]:
    """Width and height from the PNG header."""
    data = path.read_bytes()[:24]
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} is not a PNG"
    return struct.unpack(">II", data[16:24])


@pytest.mark.parametrize("name", ["icon", "dark_icon"])
def test_icons_are_square(name: str) -> None:
    """Icons are 256 px, and 512 px for high-density screens."""
    assert png_size(BRAND / f"{name}.png") == (256, 256)
    assert png_size(BRAND / f"{name}@2x.png") == (512, 512)


@pytest.mark.parametrize("name", ["logo", "dark_logo"])
def test_logos_have_the_brand_heights(name: str) -> None:
    """Logos are 128 px high, and 256 px for high-density screens."""
    width, height = png_size(BRAND / f"{name}.png")
    assert height == 128
    assert 128 <= width <= 1024
    assert png_size(BRAND / f"{name}@2x.png")[1] == 256


def test_only_brand_images() -> None:
    """Home Assistant serves only these names from the folder."""
    allowed = {f"{dark}{kind}{size}.png" for dark in ("", "dark_") for kind in ("icon", "logo") for size in ("", "@2x")}
    assert {p.name for p in BRAND.iterdir()} == allowed
