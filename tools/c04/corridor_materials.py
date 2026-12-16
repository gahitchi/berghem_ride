# SPDX-License-Identifier: GPL-3.0-only
"""Compact repeating environment materials for C04 preview meshes."""
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

@lru_cache(maxsize=8)
def material_tile(kind):
    """Author a small repeating stone or plaster swatch in metric UV space."""
    rng = np.random.default_rng(20261212)
    pixels = 256
    image = Image.new("RGB", (pixels, pixels))
    draw = ImageDraw.Draw(image)
    if kind == "grass":
        from PIL import ImageFilter

        variation = np.zeros((pixels, pixels))
        for size, amplitude in ((8, 24), (25, 16), (90, 12)):
            patch = Image.fromarray(rng.integers(0, 256, (size, size), dtype=np.uint8))
            variation += (np.asarray(patch.resize((pixels, pixels), Image.Resampling.BICUBIC)) / 255. - .5) * amplitude
        image = Image.fromarray(np.uint8(np.clip([107, 118, 71] + variation[:, :, None], 0, 255)))
        image = image.filter(ImageFilter.GaussianBlur(.8))
    elif kind in ("cobbles", "rubble"):
        cobble = kind == "cobbles"
        dx, dy = (16,16) if cobble else (28,19)
        draw.rectangle((0, 0, pixels, pixels), fill=(100, 92, 82) if cobble else (99, 92, 76))
        for row,y in enumerate(range(-dy,pixels+dy,dy)):
            for x in range(-dx,pixels+dx,dx):
                a = x + (dx//2 if row%2 else 0)+int(rng.integers(-3,4))
                b = y+int(rng.integers(-3,4))
                tone = int(rng.integers(-20,25))
                color = (137 + tone, 128 + tone, 113 + tone) if cobble else (131 + tone, 122 + tone, 101 + tone)
                draw.rounded_rectangle((a+1,b+1,a+dx-1,b+dy-2),radius=4,fill=color)
                draw.arc((a+3,b+3,a+dx-3,b+dy-4),187,301,fill=tuple(c+17 for c in color))
    elif kind in ("gate_stone", "masonry", "setts"):
        color, step, blocks = {
            "gate_stone": ((166, 157, 139), 48, 3),
            "masonry": ((128, 120, 101), 24, 6),
            "setts": ((148, 135, 120), 16, 16),
        }[kind]
        draw.rectangle((0, 0, pixels, pixels), fill=tuple(c - 27 for c in color))
        width = pixels / blocks
        for row, y in enumerate(range(0, pixels, step)):
            shift = width / 2 if row % 2 else 0
            tones = rng.integers(-15, 16, blocks)
            for cell in range(-1, blocks):
                x = int(cell * width + shift)
                draw.rectangle((x + 1, y + 1, x + width - 2, min(y + step - 2, pixels - 1)),
                               fill=tuple(int(c + tones[cell % blocks]) for c in color))
    else:
        draw.rectangle((0, 0, pixels, pixels), fill={
            "plaster": (219, 201, 168), "terracotta": (148, 86, 62), "asphalt": (106, 104, 100),
        }[kind])
        if kind == "terracotta":
            for y in range(0, pixels, 18):
                draw.line((0, y, pixels, y), fill=(114, 68, 51), width=2)
                for x in range(-12 if y % 36 else 0, pixels, 24):
                    draw.line((x, y, x + 3, y + 17), fill=(127, 71, 48), width=2)
    noise = rng.normal(0, 4 if kind != "asphalt" else 7, (pixels, pixels, 1))
    return Image.fromarray(np.uint8(np.clip(np.asarray(image, dtype=float) + noise, 0, 255)))
