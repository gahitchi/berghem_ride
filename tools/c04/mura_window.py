# SPDX-License-Identifier: GPL-3.0-only
"""Bind reference views to the exact samples of a completed native ride."""

import json
import sys
from pathlib import Path

import numpy as np
import shapely

from tools.c04.mura import STATIONS, digest, read, routes, write_json


def window(pkg, native, dest):
    line = routes(pkg)[1][1]
    result = read(native / "results.json")
    if result["manifest"] != digest(pkg / "manifest.json") or not result["same_trace"]:
        raise ValueError("unqualified trace")
    samples = [json.loads(r) for r in (native / "ride.jsonl").open()]
    path = np.array([r["position"] for r in samples])[:, [0, 2]]
    along = np.array([r.get("route", {}).get("along_m", 0) for r in samples])
    # Include the Sant'Agostino exit and end at the Colle Aperto junction.
    first = int(np.searchsorted(along, 790))
    last = int(np.argmin(np.linalg.norm(path - line.coords[-1], axis=1)))
    xy = shapely.get_coordinates(shapely.line_interpolate_point(line, STATIONS))
    targets = {
        str(z): float(
            along[first + np.argmin(np.linalg.norm(path[first:last] - p, axis=1))]
        )
        for z, p in zip(STATIONS, xy, strict=True)
    }
    if not (
        np.all(np.diff(list(targets.values())) > 0)
        and np.all(np.diff([r["tick"] for r in samples[first : last + 1]]) == 24)
        and last - first > 9000
    ):
        raise ValueError("discontinuous trace")
    views = {
        "city": [[312, -7.65, 551], [645, -67, 1400], 14],
        "clock": [[503, -20.54, 699], [975, -74, 1320], 8],
        "bastion": [[215, 21, 713], [315, -18, 523], 40],
        "palace": [[488.5, -19, 660], [474, -12, 672], 69],
        "colle": [[134, 10.43, 79], [99, 12, 89], 37],
        "curtain": [[620, -22, 682], [728, -44, 550], 32],
    }
    write_json(
        dest,
        {
            "first": first,
            "last": last,
            "begin_m": float(along[first]),
            "end_m": float(along[last]),
            "stations": STATIONS,
            "targets": targets,
            "views": views,
        },
    )


if __name__ == "__main__":
    window(*map(Path, sys.argv[1:]))
