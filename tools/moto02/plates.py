# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

out = Path("output/moto02")
pub = Path("assets/moto02")


def font(px, bold):
    return ImageFont.truetype(
        "/usr/share/fonts/noto/NotoSans-" + ("Bold" if bold else "Regular") + ".ttf", px
    )


def plate(name, title, rows, labels=("CYCLE 01", "CYCLE 02"), dest=pub, width=1056):
    w = width
    page = Image.new(
        "RGB", (2 * w + 92, 170 + sum(h + 80 for _, _, _, h in rows)), "#111b27"
    )
    draw = ImageDraw.Draw(page)

    def line(x, y, t, col="#eef3f8", px=24, bold=True):
        draw.text((x, y), t, fill=col, anchor="lm", font=font(px, bold))

    line(
        34,
        40,
        "BERGAMO RIDE      /      ZT125-U      2024      /      RECONSTRUCTION     02",
        "#ff8356",
        22,
    )
    line(32, 96, title, px=46)
    y = 143
    for a, b, tag, h in rows:
        for i, k in enumerate([a, b]):
            x = 34 + i * (w + 24)
            im = Image.open(out / (k + ".png")).convert("RGBA")
            im = ImageOps.contain(im, (w, h), Image.Resampling.LANCZOS)
            bg = Image.new("RGB", (w, h), "#e5e9ed")
            bg.paste(im, ((w - im.width) // 2, (h - im.height) // 2), im)
            page.paste(bg, (x, y))
            if labels:
                line(x, y + h + 33, labels[i], ("#b6c8dc", "#ff9064")[i], 22)
                line(x + 199, y + h + 33, tag, px=24, bold=False)
            else:
                line(x, y + h + 33, tag[i], px=24)
        y += h + 80
    page.save(dest / (name + ".jpg"), quality=94, subsampling=0)


names = {
    "hero": "Right front",
    "aft": "Left rear",
    "ride": "Rider view",
    "lower": "Clutch cover, duct and lower fairing",
    "flank": "Tank shoulder and graphics",
    "mirror": "Right mirror",
    "saddle": "Seats, tail and plate carrier",
    "nose": "Headlamp and visor",
    "spine": "Tank spine",
    "body": "Upper body and side cover",
    "head": "Front",
    "back": "Rear",
    "right": "Right side",
    "left": "Left side",
}


def pairs(prefix, keys):
    return [
        (prefix + a, prefix + b, (names[a], names[b]), 972 if a == "head" else 644)
        for a, b in keys
    ]


def compare(a, b, keys):
    return [(a + k, b + k, names[k], 644) for k in keys.split()]


plate("assembly", "Assembly and cockpit", compare("old-", "v-", "hero aft ride"))
plate(
    "bodywork",
    "Bodywork and upholstery",
    compare("old-", "v-", "flank spine saddle body"),
)
plate(
    "details",
    "Optics and mechanical finishes",
    compare("old-", "v-", "nose mirror lower"),
)
plate(
    "views",
    "Assembly at rest",
    pairs("v-", [("hero", "aft"), ("left", "right"), ("head", "back")]),
    None,
)
plate("clay", "Neutral clay", compare("oldclay-", "clay-", "body flank saddle nose"))
plate(
    "cages",
    "Control cages and limit surfaces",
    compare("wire-", "clay-", "flank saddle nose lower"),
    ("QUAD CAGE", "CLAY"),
)
plate(
    "reflections",
    "Reflection lines on isolated panels",
    compare("oldstripe-", "stripe-", "flank saddle nose"),
)
plate(
    "export",
    "GLB import in Blender",
    compare("v-", "check-", "hero lower nose ride"),
    ("MASTER", "GLB"),
    out,
)
if (out / "overlay-tail.png").exists():
    for part, items in [
        (
            "side",
            [
                ("side", "Left profile", 580),
                ("opposite", "Right profile", 595),
                ("front", "Front mask", 949),
            ],
        ),
        (
            "detail",
            [
                ("rear", "Rear three-quarter", 672),
                ("tail", "Tail", 594),
                ("engine", "Engine", 594),
            ],
        ),
    ]:
        plate(
            "register-" + part,
            "EICMA camera registration",
            [("overlay-" + k, "match-" + k, tag, h) for k, tag, h in items],
            ("OVERLAY", "CYCLE 02"),
            out,
        )
Image.open(out / "studio.png").convert("RGB").save(
    pub / "studio.jpg", quality=96, subsampling=0
)
