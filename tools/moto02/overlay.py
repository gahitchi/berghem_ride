# SPDX-License-Identifier: GPL-3.0-only
"""Compare on the camera gate, crop after registration. No per-part image deformation."""

import json
import os
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

src = Path(os.environ["A"]) / "scan03/references"
base = Path("output/moto02")
prefix = sys.argv[1]
for v in json.loads(Path("tools/moto01/poses.json").read_text()):
    k = v["slug"]
    render = base / (prefix + k + ".png")
    if not render.exists():
        continue
    pic = Image.open(src / (k + ".jpg")).convert("RGB")
    w, h = v["size"]
    assert pic.size == (w, h)
    model = (
        Image.open(render).convert("RGBA").resize(pic.size, Image.Resampling.LANCZOS)
    )
    diff = Image.new("RGB", pic.size, "#d8e0e8")
    diff.paste(model, mask=model.getchannel("A"))
    contour = ImageChops.subtract(
        model.getchannel("A").filter(ImageFilter.MaxFilter(5)),
        model.getchannel("A").filter(ImageFilter.MinFilter(3)),
    )
    detail = (
        ImageOps.grayscale(diff)
        .filter(ImageFilter.GaussianBlur(1))
        .filter(ImageFilter.FIND_EDGES)
        .point(lambda x: min(200, max(0, 5 * x - 42)))
    )
    trace = Image.blend(pic, ImageOps.grayscale(pic).convert("RGB"), 0.32)
    trace.paste("#ffb533", (0, 0, w, h), detail)
    trace.paste("#00f3fe", (0, 0, w, h), contour)
    for tag, img in [("photo-", pic), ("match-", diff), ("overlay-", trace)]:
        img.crop(v["crop"] or (0, 0, w, h)).save(base / (tag + k + ".png"))
