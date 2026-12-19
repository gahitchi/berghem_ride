# SPDX-License-Identifier: GPL-3.0-only
"""Measure the collision surface under the recorded chassis path every 0.1 m."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

from geo.world_mesh import decode
from tools.c04.ride_session import load_preview_manifest

root = Path("../repo/output/cycle08/owner-review")
manifest, digest = load_preview_manifest(root)
part = next(x for x in manifest["parts"] if x["id"] == "ground-+2-+0")
raw = (root / part["id"] / "mesh.brmesh").read_bytes()
if hashlib.sha256(raw).hexdigest() != part["payload_sha256"]:
    raise ValueError("Ground changed")
mesh = decode(raw)
tri = np.asarray(mesh.vertices)[:, :3][np.asarray(mesh.triangles)[:, :3]]
normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
tri = tri[normal[:, 1] > 0]
a = tri[:, 0]
u = tri[:, 1] - a
v = tri[:, 2] - a
det = u[:, 0] * v[:, 2] - v[:, 0] * u[:, 2]


def ground(x, z):
    dx = x - a[:, 0]
    dz = z - a[:, 2]
    s = (dx * v[:, 2] - dz * v[:, 0]) / det
    t = (dz * u[:, 0] - dx * u[:, 2]) / det
    inside = (s >= -1e-8) & (t >= -1e-8) & (s + t <= 1.00000001)
    return (a[:, 1] + s * u[:, 1] + t * v[:, 1])[inside].max()


result = {"mesh": part["payload_sha256"]}
for profile in ("physics03", "damage"):
    base = Path(sys.argv[1]) / profile
    if json.loads((base / "process.json").read_text())["manifest"] != digest:
        raise ValueError("World changed")
    for case in ("up", "down", "return"):
        r = np.genfromtxt(base / (case + ".csv"), delimiter=",", names=True)
        arc = np.r_[0, np.hypot(np.diff(r["x"]), np.diff(r["z"])).cumsum()]
        m = np.arange(0, arc[-1], 0.1)
        x, z = (np.interp(m, arc, r[k]) for k in ("x", "z"))
        y = np.array([ground(i, j) for i, j in zip(x, z)])
        # Deviation from the chord between points 0.5 m either side.
        deviation = 1000 * (y[5:-5] - 0.5 * (y[10:] + y[:-10]))
        index = abs(deviation).argmax() + 5
        result[profile + "/" + case] = {
            "rise_m": y[-1] - y[0],
            "extreme_mm": deviation[index - 5],
            "p95_abs_mm": np.percentile(abs(deviation), 95),
            "at_m": m[index],
            "xz": [x[index], z[index]],
        }
print(json.dumps(result, indent=2, allow_nan=False))
