# SPDX-License-Identifier: GPL-3.0-only
"""Compare the accepted and added roadside faces with identical native starts."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import shape

from geo.archive import digest
from geo.world_mesh import decode
from tools.c04.corridor_ground import local
from tools.c04.corridor_overlay import FACADE
from tools.c04.funicolare_ride import runner
from tools.c04.integrated_terrain import mesh_arrays
from tools.c04.viale import PARENT, SHA, pinned


def compare(session, output):
    pinned(PARENT / "manifest.json", SHA)
    manifest = json.loads((session / "manifest.json").read_bytes())
    for name in [FACADE, "route.geojson"]:
        expected = (
            manifest["castle_facade_sha256"]
            if name == FACADE
            else digest(PARENT / name)
        )
        pinned(session / name, expected)
    line = local(
        shape(
            json.loads((session / "route.geojson").read_bytes())["features"][0][
                "geometry"
            ]
        )
    )
    old, new = [decode((pkg / FACADE).read_bytes()) for pkg in (PARENT, session)]
    if (
        new.vertices[: len(old.vertices)] != old.vertices
        or new.triangles[: len(old.triangles)] != old.triangles
    ):
        raise ValueError("lost Cycle 06 obstructions")
    v, f = mesh_arrays(new)
    xy = v[f[len(old.triangles) :, :3]][:, :, [0, 2]]
    distance = shapely.distance(line, shapely.linestrings(xy)).min()
    if distance < 2.6:
        raise ValueError("road envelope")
    results = {}
    for name, s, side in [
        ("wall", 128, -1),
        ("driveway", 149, -1),
        ("tree", 217.3, 1),
        ("lamp", 307, 1),
        ("parapet", 749, 1),
        ("bollard", 763.36, 1),
    ]:
        c = np.array(line.interpolate(s).coords[0])
        t = (
            np.array(line.interpolate(s + 0.35).coords[0])
            - line.interpolate(s - 0.35).coords[0]
        )
        n = side * t[::-1] * [-1, 1] / np.linalg.norm(t)
        x, z = np.floor(c / 480).astype(int)
        part = f"ground-+{x}-+{z}"
        depth = []
        for pkg in [PARENT, session]:
            cmd = [
                str(runner),
                str(pkg / part / "mesh.brmesh"),
                "600",
                "4.5",
                "--road-spawn=" + ",".join(map(str, [*c, *n])),
                "--lean-assist",
                "--require-all-triangles",
                f"--facade-mesh={pkg / FACADE}",
            ]
            run = subprocess.run(cmd, capture_output=True, check=True)
            data = [json.loads(row) for row in run.stdout.splitlines()]
            if not all(row["facade_collision_loaded"] for row in data):
                raise ValueError("missing collision")
            pos = np.array([row["position"] for row in data])[:, [0, 2]]
            depth.append(float(np.max((pos - c) @ n)))
        results[name] = {
            "chainage": s,
            "side": side,
            "part": part,
            "accepted_m": depth[0],
            "candidate_m": depth[1],
        }
    receipt = {
        "manifest": digest(session / "manifest.json"),
        "accepted_faces": len(old.triangles),
        "added_faces": len(xy),
        "min_edge_distance_m": float(distance),
        "max_outward_chassis_travel": results,
    }
    with output.open("x") as f:
        json.dump(receipt, f, indent=2)
    print(json.dumps(results, indent=2))
    if any(d["candidate_m"] >= d["accepted_m"] for d in results.values()):
        raise ValueError("impact did not reduce travel")


if __name__ == "__main__":
    compare(Path(sys.argv[1]), Path(sys.argv[2]))
