# SPDX-License-Identifier: GPL-3.0-only
import json
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

base = Path("output/moto01")
pub = Path("assets/moto01")
refs = Path(os.environ["A"]) / "scan03/references"
for v in json.loads(Path("tools/moto01/poses.json").read_text()):
    name = v["slug"]
    for orig, file in [
        (True, refs / (name + ".jpg")),
        (False, base / ("v-" + name + ".png")),
    ]:
        image = Image.open(file)
        if v["crop"]:
            image = image.crop(
                tuple(round(x * image.width / v["size"][0]) for x in v["crop"])
            )
        image.save(base / (("photo-" if orig else "match-") + name + ".png"))


def font(n, bold=True):
    return ImageFont.truetype(
        "/usr/share/fonts/noto/NotoSans-" + ("Bold" if bold else "Regular") + ".ttf", n
    )


def text(p, xy, words, size, color, bold=True):
    ImageDraw.Draw(p).text(xy, words, font=font(size, bold), fill=color, anchor="lm")


def plate(dst, name, title, rows, w=936):
    cols = 2
    width = cols * w + 88
    sheet = Image.new(
        "RGB", (width, 166 + sum(height + 86 for height, _ in rows)), "#111a24"
    )
    text(
        sheet,
        (34, 38),
        "BERGAMO RIDE      /      ZT125-U      +      2024      /      RECONSTRUCTION     01",
        22,
        "#ff8150",
    )
    text(sheet, (32, 96), title, 47, "white")
    y = 145
    for height, row in rows:
        for i, (tag, label) in enumerate(row):
            x = 32 + i * (w + 24)
            im = Image.open(base / (tag + ".png")).convert("RGBA")
            bg = Image.new("RGB", (w, height), "#e5e9ed")
            im = ImageOps.contain(im, bg.size, Image.Resampling.LANCZOS)
            bg.paste(im, ((w - im.width) // 2, (height - im.height) // 2), im)
            sheet.paste(bg, (x, y))
            text(sheet, (x, y + height + 31), label, 24, "#edf5ff")
        y += height + 86
    sheet.save(dst / (name + ".jpg"), quality=94, subsampling=0)


def pair(a, b, c, d, h=570):
    return h, [("v-" + a, b), ("v-" + c, d)]


plate(
    pub,
    "views",
    "Assembly at rest",
    [
        pair("hero", "Right front", "aft", "Left rear"),
        pair("left", "Left profile", "right", "Right profile"),
        pair("head", "Front", "back", "Rear", 780),
    ],
)
plate(
    pub,
    "details",
    "Controls and running gear",
    [
        pair(
            "ride",
            "Rider view   /   illustrative eye point",
            "meter",
            "LCD   /   static sample in Blender",
        ),
        pair("controls", "Throttle and front brake", "tank", "Tank and shroud"),
        pair("power", "Clutch cover and exhaust", "chain", "Final drive"),
        pair("wheel", "Front disc and tread", "tailseat", "Seat and tail", 730),
    ],
)
plate(
    pub,
    "changes",
    "Scan 02 and Cycle 01",
    [
        (
            h,
            [
                ("base-" + v, "Scan 02   /   " + title),
                ("v-" + v, "Cycle 01   /   " + title),
            ],
        )
        for v, title, h in [
            ("hero", "Assembly", 566),
            ("ride", "Rider view", 566),
            ("power", "Engine", 566),
            ("wheel", "Front wheel", 748),
        ]
    ],
)
for suffix, items in [
    (
        "body",
        [
            ("bessone", "Moto Bessone, May 2024", 960),
            ("front", "EICMA, front", 840),
            ("side", "EICMA, left", 524),
            ("rear", "EICMA, rear three-quarter", 610),
        ],
    ),
    (
        "detail",
        [
            ("opposite", "EICMA, right", 536),
            ("tail", "EICMA, tail", 536),
            ("engine", "EICMA, engine", 536),
            ("cockpit", "EICMA, controls", 536),
        ],
    ),
]:
    plate(
        base,
        "reference-" + suffix,
        "Photographic comparisons",
        [
            (h, [("photo-" + v, title), ("match-" + v, "Cycle 01   /   same camera")])
            for v, title, h in items
        ],
    )
Image.open(base / "studio.png").convert("RGB").save(
    pub / "studio.jpg", quality=95, subsampling=0
)
