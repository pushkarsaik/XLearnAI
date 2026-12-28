"""Uploads that used to crash the Doubt Solver or be read wrongly.

Run from the XLearnAI folder:  python -m pytest tests -q
"""
import io

import numpy as np
import pytest
from PIL import Image

from xray_images import MIN_SIDE, open_upload


def saved(image, fmt="PNG", **options):
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, **options)
    buffer.seek(0)
    return buffer


def xray():
    """A bright 'bone' on a dark background, with a gradient so values differ."""
    values = np.tile(np.linspace(10, 90, 160), (120, 1))
    values[:, 60:90] = 220
    return values.astype("uint8")


@pytest.mark.parametrize("scale", [16, 257])          # 12-bit data in 16 bits, and full 16-bit
def test_16_bit_png_keeps_its_detail(scale):
    image, problem = open_upload(saved(Image.fromarray(xray().astype("uint16") * scale)))
    assert problem is None and image.mode == "RGB"
    gray = np.asarray(image.convert("L")).astype(int)
    assert gray[:, 60:90].min() == 255 and gray[:, 0].max() == 0      # not clipped to white
    assert np.unique(gray).size > 50


def test_8_bit_images_are_not_changed():
    image, _ = open_upload(saved(Image.fromarray(xray())))
    assert np.array_equal(np.asarray(image.convert("L")), xray())


def test_phone_photo_is_turned_upright():
    exif = Image.Exif()
    exif[0x112] = 6                                    # "rotate 90 degrees to view"
    image, _ = open_upload(saved(Image.fromarray(xray()), "JPEG", exif=exif))
    assert image.size == (120, 160)


def test_transparent_background_becomes_black():
    rgba = Image.fromarray(xray()).convert("RGBA")
    rgba.putpixel((0, 0), (255, 255, 255, 0))
    image, _ = open_upload(saved(rgba))
    assert image.getpixel((0, 0)) == (0, 0, 0)


def test_damaged_files_give_a_message_instead_of_an_error():
    jpeg = saved(Image.fromarray(xray()), "JPEG").getvalue()
    for content in (b"", b"%PDF-1.4 not an image", jpeg[: len(jpeg) // 2]):
        image, problem = open_upload(io.BytesIO(content))
        assert image is None and "couldn't be opened" in problem


def test_tiny_image_is_refused():
    image, problem = open_upload(saved(Image.new("L", (MIN_SIDE - 1, 300))))
    assert image is None and "too small" in problem
