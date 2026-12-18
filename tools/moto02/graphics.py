# SPDX-License-Identifier: GPL-3.0-only
"""Original paint paths in the side elevation (forward, height) in mm."""

import json
from pathlib import Path

from PIL import Image, ImageDraw

out = Path("output/moto02")
blue = "#263e60"
orange = "#ff5326"
white = "#f6f5ee"
black = "#151921"
regions = {
    "tank": (530, 590, 1170, 990),
    "tail": (-60, 540, 460, 980),
    "belly": (540, 180, 1060, 380),
}
(out / "extent.json").write_text(json.dumps(regions))
for side in ("L", "R"):
    sign = 1 if side == "R" else -1
    for part, (a, b, c, d) in regions.items():
        w, h = c - a, d - b
        im = Image.new("RGB", (6 * w, 6 * h), blue)

        def poly(points, col=orange, im=im, a=a, d=d):
            ImageDraw.Draw(im).polygon(
                [(round(6 * (x - a)), round(6 * (d - z))) for x, z in points], col
            )

        if part == "tank":
            poly(
                [
                    (721, 917),
                    (808, 858),
                    (812, 823),
                    (861, 760),
                    (834, 773),
                    (773, 848),
                    (805, 786),
                ]
            )
            poly(
                [
                    (788, 776),
                    (923, 716),
                    (974, 685),
                    (1012, 686),
                    (1135, 633),
                    (1058, 619),
                    (891, 667),
                ]
            )
            poly([(814, 757), (907, 709), (961, 680), (934, 704)], black)
            poly(
                [
                    (895, 674),
                    (1029, 648),
                    (1051, 635),
                    (1039, 611),
                    (1025, 617),
                    (1039, 635),
                    (1025, 642),
                ],
                black,
            )
            # Block racing numerals in a common inclined baseline, legible from either side
            glyphs = [
                [(0, 0), (11, 0), (11, 32), (0, 32)],
                [
                    (0, 24),
                    (0, 32),
                    (42, 32),
                    (42, 12),
                    (10, 12),
                    (10, 8),
                    (42, 8),
                    (42, 0),
                    (0, 0),
                    (0, 20),
                    (32, 20),
                    (32, 24),
                ],
                [
                    (42, 32),
                    (0, 32),
                    (0, 12),
                    (32, 12),
                    (32, 8),
                    (0, 8),
                    (0, 0),
                    (42, 0),
                    (42, 20),
                    (10, 20),
                    (10, 24),
                    (42, 24),
                ],
            ]
            for i, path in enumerate(glyphs):

                def tx(u, v, i=i, sign=sign):
                    y = 931 + sign * (u + [0, 14, 59][i] - 51 + v * 0.22)
                    return y, 669 - (y - 931) * 0.37 + v

                poly([tx(u, v) for u, v in path], white)
            for y in [1035, 1074]:
                poly(
                    [
                        (y - 14, 685 - (y - 1000) * 0.43),
                        (y + 4, 679 - (y - 1000) * 0.43),
                        (y + 17, 659 - (y - 1000) * 0.43),
                        (y, 666 - (y - 1000) * 0.43),
                    ],
                    black,
                )
                poly(
                    [
                        (y - 12, 685 - (y - 1000) * 0.43),
                        (y - 3, 681 - (y - 1000) * 0.43),
                        (y + 10, 664 - (y - 1000) * 0.43),
                        (y + 25, 657 - (y - 1000) * 0.43),
                        (y + 30, 649 - (y - 1000) * 0.43),
                        (y + 4, 659 - (y - 1000) * 0.43),
                    ],
                    white,
                )
        if part == "tail":
            poly(
                [
                    (4, 939),
                    (172, 898),
                    (238, 831),
                    (424, 575),
                    (417, 573),
                    (227, 823),
                    (162, 867),
                ]
            )
        if part == "belly":
            # Each polygon is a separate stroke. The baseline follows the lower return.
            paths = [
                [
                    [
                        (0, 40),
                        (44, 40),
                        (44, 33),
                        (15, 9),
                        (44, 9),
                        (44, 0),
                        (0, 0),
                        (0, 8),
                        (29, 31),
                        (0, 31),
                    ]
                ],
                [
                    [
                        (0, 5),
                        (0, 35),
                        (5, 40),
                        (39, 40),
                        (44, 35),
                        (44, 5),
                        (39, 0),
                        (5, 0),
                    ],
                    [(10, 10), (34, 10), (34, 30), (10, 30)],
                ],
                [
                    [
                        (0, 0),
                        (0, 40),
                        (10, 40),
                        (34, 16),
                        (34, 40),
                        (44, 40),
                        (44, 0),
                        (34, 0),
                        (10, 24),
                        (10, 0),
                    ]
                ],
                [
                    [
                        (0, 40),
                        (44, 40),
                        (44, 30),
                        (27, 30),
                        (27, 0),
                        (17, 0),
                        (17, 30),
                        (0, 30),
                    ]
                ],
                [
                    [
                        (0, 0),
                        (0, 40),
                        (44, 40),
                        (44, 31),
                        (10, 31),
                        (10, 25),
                        (41, 25),
                        (41, 16),
                        (10, 16),
                        (10, 9),
                        (44, 9),
                        (44, 0),
                    ]
                ],
                [
                    [
                        (44, 40),
                        (5, 40),
                        (0, 35),
                        (0, 16),
                        (34, 16),
                        (34, 9),
                        (0, 9),
                        (0, 0),
                        (39, 0),
                        (44, 5),
                        (44, 24),
                        (10, 24),
                        (10, 31),
                        (44, 31),
                    ]
                ],
            ]
            for i, loops in enumerate(paths):

                def tx(u, v, i=i, sign=sign):
                    y = 799 + sign * (i * 50 + u - 151 + v * 0.22) * 1.12
                    return y, 233 - (y - 799) * 0.145 + v * min(
                        1.05, 1.43 - abs(y - 784) * 0.0046
                    )

                for j, path in enumerate(loops):
                    poly([tx(u, v) for u, v in path], blue if j else orange)
        im.resize((w * 3, h * 3), Image.Resampling.LANCZOS).save(
            out / (side + "-" + part + ".png")
        )
