"""Shared grayscale input and conservative background-marker removal."""
import cv2
import numpy as np
from PIL import Image, ImageOps

SIZE = 128


def clean_image(image):
    gray = np.asarray(image.convert("L").resize((320, 320), Image.Resampling.BILINEAR))
    # Find compact bright strokes on the dark margins. Protect structures
    # connected to a broad bright region, including bone near an image edge.
    background = cv2.medianBlur(gray, 49)
    strokes = ((gray.astype("int16") - background > 25) & (background < 85)).astype("uint8")
    count, labels, stats, _ = cv2.connectedComponentsWithStats(strokes)
    mask = np.zeros_like(gray)
    for i in range(1, count):
        x, y, w, h, area = stats[i]
        if min(x, y, 320-x-w, 320-y-h) > 86:
            continue
        if not (4 <= area <= 1200 and 2 <= w <= 65 and 2 <= h <= 65):
            continue
        nearby = background[max(0,y-5):y+h+5, max(0,x-5):x+w+5]
        if np.percentile(nearby, 95) < 85:
            mask[labels == i] = 255
    if mask.any():
        gray = cv2.inpaint(gray, cv2.dilate(mask, np.ones((5,5), np.uint8)), 3, cv2.INPAINT_TELEA)
    return Image.fromarray(gray)


def pixels(image):
    return np.asarray(clean_image(image).resize((SIZE, SIZE), Image.Resampling.BILINEAR))[..., None]


MIN_SIDE = 64
UNREADABLE = ("This file couldn't be opened as an image. It may be damaged or only partly "
              "downloaded. Please try another JPG or PNG.")


def open_upload(file):
    """Read an uploaded X-ray. Returns (RGB image, None) or (None, message for the user).

    X-ray software often exports 16-bit PNGs. Pillow clips those to white when it converts
    them to RGB, which hid the bones and made fractures score as normal, so the full
    brightness range is scaled to 8 bits first. Phone photos are turned the right way up."""
    try:
        image = Image.open(file)
        image.load()
        image = ImageOps.exif_transpose(image)
        if image.mode.startswith("I") or image.mode == "F":
            values = np.asarray(image, dtype="float32")
            low, high = float(values.min()), float(values.max())
            image = Image.fromarray(((values - low) * (255 / max(high - low, 1e-6))).round().astype("uint8"))
        elif "A" in image.getbands() or "transparency" in image.info:
            image = image.convert("RGBA")
            image = Image.alpha_composite(Image.new("RGBA", image.size, "black"), image)
        image = image.convert("RGB")
    except Exception:                       # damaged file, not an image, or far too large
        return None, UNREADABLE
    if min(image.size) < MIN_SIDE:
        return None, f"This image is too small to read ({image.width} × {image.height} pixels). Please upload a larger one."
    return image, None
