"""Original 2x LCD artwork using the project's 640 x 400 Zontes LCD layout."""

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

im = Image.new("RGB", (1280, 800), "#0c1015")
d = ImageDraw.Draw(im)
ink = "#142022"


def line(xy, w=2, c=ink):
    d.line([(2 * x, 2 * y) for x, y in xy], c, round(2 * w), joint="curve")


def label(x, y, t, h=13, c=ink):
    d.text(
        (x * 2, y * 2),
        t,
        c,
        font=ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Bold.ttf", 2 * h),
        anchor="mm",
    )


def digits(x, y, h, t):
    for k in t:
        if k in ".:":
            label(x, y + 0.52 * h, k, h)
            x += 0.24 * h
            continue
        p = [
            (x + h * (a + 0.08 * (1 - b)), y + h * b)
            for a, b in [(0, 0), (0.54, 0), (0.54, 0.5), (0.54, 1), (0, 1), (0, 0.5)]
        ]
        for j, (a, b) in enumerate(
            [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 0), (5, 2)]
        ):
            u, v = p[a], p[b]
            c = (
                ink
                if "abcdefg"[j]
                in [
                    "abcdef",
                    "bc",
                    "abdeg",
                    "abcdg",
                    "bcfg",
                    "acdfg",
                    "acdefg",
                    "abc",
                    "abcdefg",
                    "abcdfg",
                ][int(k)]
                else "#a7b5ac"
            )
            line(
                [
                    (u[0] * f + v[0] * (1 - f), u[1] * f + v[1] * (1 - f))
                    for f in (0.08, 0.92)
                ],
                0.095 * h,
                c,
            )
        x += 0.78 * h


d.rounded_rectangle((227, 103, 1040, 686), 8, "#bbcabe")
label(147, 82, "N", 48)
label(147, 111, "GEAR", 11)


def rpm(i):
    return (129 + i * 34, 192 - i * 36) if i < 3 else (231 + (i - 3) * 31, 84)


line([rpm(0), rpm(3), rpm(12)], 2)
for i in range(48):
    x, y = rpm((i + 0.5) / 4)
    line(
        [(x, y - 4), (x, y - 20)],
        5,
        ink if i < 6 else "#a7b5ac" if i < 37 else "#be3830",
    )
for i in range(13):
    x, y = rpm(i)
    label(x, y + 12, str(i))
label(474, 114, "×1000 rpm", 11)
digits(399, 136, 92, "0")
label(478, 221, "km/h", 14)
for i, y in enumerate([260, 309]):
    for j in range(8):
        x = 126 + j * 12
        z = y - j * 11
        d.polygon(
            [
                (2 * x, 2 * z),
                (2 * x + 18, 2 * z - 18),
                (2 * x + 18, 2 * z - 45),
                (2 * x, 2 * z - 27),
            ],
            ink if j < [3, 6][i] else "#a7b5ac",
        )
    line([(126, y + 4), (224, y - 86)])
    label(128, y + 16, "CE"[i])
    label(231, y - 78, "HF"[i])
label(281, 271, "TRIP", 14)
digits(247, 292, 33, "12.5")
digits(430, 269, 23, "10:24")
for i, t in enumerate(["←", "N", "EFI", "°C", "F", "→", "HI", "ABS", "(!)", "+ −"]):
    x, y = (51 if i < 5 else 582), 54 + 69 * (i % 5)
    c = "#32ff84" if i == 1 else "#ee991d" if i == 7 else "#666e74"
    if t in "←→":
        sign = -1 if i == 0 else 1
        line(
            [
                (x + a * sign, y + b)
                for a, b in [
                    (-14, 4),
                    (1, 4),
                    (1, 10),
                    (14, 0),
                    (1, -10),
                    (1, -4),
                    (-14, -4),
                    (-14, 4),
                ]
            ],
            2,
            c,
        )
    else:
        label(x, y, t, 28 if i == 1 else 15, c)
        if i == 7:
            d.ellipse(
                (2 * x - 36, 2 * y - 36, 2 * x + 36, 2 * y + 36), outline=c, width=3
            )
im.save("output/moto01/lcd.png")
# Flatten the project's original re-inked tank and tail paths over the same satin paint.

for side in "LR":
    for k, w in [("tank", 1536), ("tail", 768)]:
        key = side + "-" + k
        decal = Image.open(
            Path(os.environ["A"]) / "scan03/source/vectors" / (key + ".png")
        ).convert("RGBA")
        base = Image.new("RGB", decal.size, (41, 61, 89))
        base.paste(decal, mask=decal.getchannel("A"))
        base.resize(
            (w, round(w * base.height / base.width)), Image.Resampling.LANCZOS
        ).save("output/moto01/" + key + "-color.png")
