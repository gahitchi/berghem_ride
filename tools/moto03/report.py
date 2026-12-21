# SPDX-License-Identifier: GPL-3.0-only
"""Make a compact visual and numeric receipt from a completed qualification."""

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

out = Path(os.environ["OUT"])
mode = sys.argv[1]
data = {
    name: json.loads((out / (name + ".json")).read_text())
    for name in ["blender", "fit", "sections", "vision", "godot"]
}
data["cad_mode"] = mode
data["artifact_sha256"] = {
    path.name: hashlib.sha256(path.read_bytes()).hexdigest()
    for path in sorted(out.iterdir())
    if path.suffix in {".glb", ".blend", ".res", ".step", ".brep"}
    or path.name in {"cad.json", "components.json"}
}
data["resources"] = [
    json.loads(line) for line in (out / "resources.jsonl").read_text().splitlines()
]
data["source_sha256"] = {
    str(path): hashlib.sha256(path.read_bytes()).hexdigest()
    for path in sorted(Path("tools/moto03").glob("*"))
    if path.is_file()
}
data["source_sha256"]["tools/moto01/poses.json"] = hashlib.sha256(
    Path("tools/moto01/poses.json").read_bytes()
).hexdigest()
(out / "summary.json").write_text(json.dumps(data, indent=2, allow_nan=False))
page = Image.new("RGB", (1400, 1300), "#101a23")
draw = ImageDraw.Draw(page)


def label(x, y, txt, size=21, color="#ecf2f6"):
    font = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Bold.ttf", size)
    draw.text((x, y), txt, fill=color, font=font, anchor="lm")


def place(name, box):
    image = Image.open(out / (name + ".png")).convert("RGB")
    assert np.asarray(image).std() > 12
    x, y, w, h = box
    image = ImageOps.contain(image, (w, h), Image.Resampling.LANCZOS)
    page.paste(image, (x + (w - image.width) // 2, y + (h - image.height) // 2))


orange = "#ff965c"
label(
    40,
    38,
    "BERGAMO RIDE      /      TOOLCHAIN 03      /      SYNTHETIC FIXTURES",
    18,
    orange,
)
label(40, 88, "From mechanical solids to runtime surfaces", 38)
place("studio", (40, 138, 770, 640))
place("eevee", (836, 138, 524, 425))
place("section", (836, 602, 524, 250))
label(40, 813, "Cycles    /    Machined plate, swept tube and section panel")
label(858, 583, "Eevee   •   Software OpenGL", 16, orange)
label(
    40,
    881,
    "Paint, alloys, steel, rubber, polymers, upholstery, optics, light and marking",
    20,
)
place("finishes", (40, 908, 1320, 150))
fit = data["fit"]
for i, name in enumerate(["before", "after"]):
    x = 40 + 660 * i
    place(name, (x, 1074, 262, 202))
    row = fit[name]
    label(x + 285, 1110, "Withheld view   /   " + name, 21, orange)
    label(x + 285, 1154, f"Overlap    {row['iou']:.2%}", 23)
    label(x + 285, 1196, f"Mean boundary    {row['boundary_px']:.2f} px", 20)
    label(x + 285, 1236, f"Landmark RMS    {row['landmark_rms_px']:.2f} px", 20)
page.save(out / "plate.jpg", quality=90, subsampling=0)
print("Passed", mode, "qualification in", out)
