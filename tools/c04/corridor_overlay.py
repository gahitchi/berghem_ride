# SPDX-License-Identifier: GPL-3.0-only
"""Immutable package deltas and geometry-derived chassis-only obstructions."""

import json
import os
import sys
from pathlib import Path

import numpy as np

from geo.archive import digest
from geo.world_mesh import decode
from tools.c04 import collision_condition as codec
from tools.c04.corridor_sources import write_json
from tools.c04.integrated_terrain import mesh_arrays, write_mesh
from tools.c04.roadside_pass import pinned

FACADE = "castle-facades.brmesh"


def stage(base, out, expected, changes):
    pinned(base / "manifest.json", expected)
    m = json.loads((base / "manifest.json").read_bytes())
    if m["production_admitted"]:
        raise ValueError("review packages only")
    out.mkdir(exist_ok=False)
    for path in base.rglob("*"):
        rel = path.relative_to(base)
        if path.is_dir():
            (out / rel).mkdir()
        elif str(rel) not in {"manifest.json", *changes}:
            (out / rel).symlink_to(
                os.path.relpath(path.resolve(strict=True), (out / rel).parent)
            )
    return m


def append_faces(base, out, m, triangles):
    pinned(base / FACADE, m["castle_facade_sha256"])
    source = decode((base / FACADE).read_bytes())
    v, f = mesh_arrays(source)
    t = np.array(triangles, dtype="f4").astype(float)
    if np.any(codec.crosses(t)[:, 1] != 0):
        raise ValueError("nonvertical chassis surface")
    points, indices = np.unique(t.reshape(-1, 3), axis=0, return_inverse=True)
    v2 = np.vstack([v, points])
    f2 = np.vstack(
        [
            f,
            np.column_stack(
                [indices.reshape(-1, 3) + len(v), np.zeros((len(t), 2), int)]
            ),
        ]
    )
    if np.any(
        np.linalg.norm(codec.crosses(codec.quantized(v2)[f2[len(f) :, :3]]), axis=1)
        <= codec.MIN_CROSS
    ):
        raise ValueError("codec degeneration")
    blob = write_mesh(source.origin, v2, f2, 2)
    result = decode(blob)
    if (
        result.vertices[: len(v)] != source.vertices
        or result.triangles[: len(f)] != source.triangles
    ):
        raise ValueError("lost previous geometry")
    (out / FACADE).write_bytes(blob)
    m["castle_facade_sha256"] = digest(out / FACADE)
    return len(t)


def close_station(out):
    from tools.c04.close_funicolare import ACCEPTED, HASH
    from tools.c04.funicolare import relative

    m = stage(ACCEPTED, out, HASH, {FACADE})
    v, f = mesh_arrays(decode((ACCEPTED / FACADE).read_bytes()))
    t = v[f[:, :3]]
    xy = relative(t.mean(axis=1)[:, [0, 2]])
    seat = []
    for x, d in [(4.34, 3.55), (9.25, 4.86)]:
        near = t[(abs(xy[:, 0] - x) < 1.18) & (abs(xy[:, 1] - d) < 0.29)]
        slats = near[np.abs(np.ptp(near[:, :, 1], axis=1) - 0.115) < 1e-4]
        if len(slats) != 24:
            raise ValueError("bench profile changed")
        # These low barriers clear the Jolt box. Sweep each actual vertical
        # edge by a nominal wheel radius to represent the omitted wheel body.
        rim = slats.copy()
        rim[:, :, 1] = np.where(
            rim[:, :, 1] > slats[:, :, 1].mean(),
            slats[:, :, 1].max() + 0.30,
            slats[:, :, 1].max(),
        )
        seat.extend(rim)
    count = append_faces(ACCEPTED, out, m, seat)
    m["bench_chassis_extension"] = {"source": HASH, "triangles": count, "up_m": 0.30}
    write_json(out / "manifest.json", m)
    print(digest(out / "manifest.json"))


if __name__ == "__main__":
    close_station(Path(sys.argv[1]))
