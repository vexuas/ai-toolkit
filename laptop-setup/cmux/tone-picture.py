#!/usr/bin/env python3
"""Rebuild autumn-leaves.jpg: darken the pale areas so terminal text stays readable."""
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

WIDTH = 3200
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
HIGHLIGHT_START = 62.0
HIGHLIGHT_KEPT = 0.30
FACE_BRIGHTNESS = 0.85
# Traced by hand on a 2499px wide copy, so this only fits this picture.
FACE_TRACED_WIDTH = 2499
FACE = [
    (955, 340), (1080, 265), (1230, 235), (1400, 275), (1450, 430), (1400, 560),
    (1310, 655), (1235, 695), (1115, 645), (1005, 575), (955, 480),
]


def find_vivid_areas(pixels: np.ndarray) -> np.ndarray:
    """1 for leaves and hair, 0 for pale areas, in between for skin."""
    brightest = pixels.max(2)
    saturation = ndimage.gaussian_filter((brightest - pixels.min(2)) / np.maximum(brightest, 1), 4)
    ramp = np.clip((saturation - 0.42) / 0.30, 0, 1)
    vivid = ramp * ramp * (3 - 2 * ramp)

    red, green, blue = (ndimage.gaussian_filter(pixels[..., i], 5) for i in range(3))
    hue = 60 * (green - blue) / np.maximum(red - blue, 1)
    is_skin = (
        (red >= green) & (green >= blue) & (hue > 12) & (hue < 36) & (saturation > 0.27) & (red > 95)
    )
    skin = ndimage.gaussian_filter(ndimage.binary_opening(is_skin, iterations=6).astype(np.float32), 8)
    return np.maximum(vivid, skin * 0.75)


def build_face_mask(height: int, width: int) -> np.ndarray:
    mask = Image.new("L", (width, height), 0)
    scale = width / FACE_TRACED_WIDTH
    ImageDraw.Draw(mask).polygon([(x * scale, y * scale) for x, y in FACE], fill=255)
    return ndimage.gaussian_filter(np.asarray(mask).astype(np.float32) / 255, 22)


def tone(pixels: np.ndarray) -> np.ndarray:
    luma = pixels @ LUMA
    smooth = ndimage.gaussian_filter(luma, 3) * 0.6 + luma * 0.4
    highlight = np.maximum(smooth - HIGHLIGHT_START, 0)
    darkened = (np.minimum(smooth, HIGHLIGHT_START) + highlight * HIGHLIGHT_KEPT) / np.maximum(smooth, 1)

    vivid = find_vivid_areas(pixels)
    gain = vivid + (1 - vivid) * darkened
    # Darkening only the pale parts makes the eyes look wrong, so the face is dimmed evenly.
    face = build_face_mask(*luma.shape)
    gain = gain * (1 - face) + FACE_BRIGHTNESS * face
    return pixels * gain[..., None]


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: tone-picture.py ORIGINAL OUTPUT.jpg", file=sys.stderr)
        return 2
    original = Image.open(sys.argv[1]).convert("RGB")
    resized = original.resize((WIDTH, round(original.height * WIDTH / original.width)), Image.LANCZOS)
    toned = tone(np.asarray(resized).astype(np.float32))
    Image.fromarray(toned.clip(0, 255).astype("uint8")).save(sys.argv[2], quality=94, subsampling=0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
