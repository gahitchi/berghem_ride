# SPDX-License-Identifier: GPL-3.0-only
"""Measure the TRS hierarchy and packed positions in the pinned Reconstruction 02 GLB."""

import json
import struct

import numpy as np
from scipy.spatial.transform import Rotation

with open("assets/moto02/ZT125-U.glb", "rb") as f:
    f.seek(12)
    size, tag = struct.unpack("<II", f.read(8))
    doc = json.loads(f.read(size))
    f.read(8)
    buf = f.read()


def walk(i, t):
    n = doc["nodes"][i]
    name = n["name"]
    x = np.eye(4)
    x[:3, :3] = Rotation.from_quat(n.get("rotation", [0, 0, 0, 1])).as_matrix() * n.get(
        "scale", [1] * 3
    )
    x[:3, 3] = n.get("translation", [0] * 3)
    x = t @ x
    if "mesh" in n and i in (13, 46):
        points = []
        for prim in doc["meshes"][n["mesh"]]["primitives"]:
            p = doc["accessors"][prim["attributes"]["POSITION"]]
            view = doc["bufferViews"][p["bufferView"]]
            assert (
                p["componentType"] == 5126
                and p["type"] == "VEC3"
                and view.get("byteStride", 12) == 12
            )
            points.extend(
                np.frombuffer(
                    buf,
                    np.float32,
                    p["count"] * 3,
                    view.get("byteOffset", 0) + p.get("byteOffset", 0),
                ).reshape(-1, 3)
            )
        pts = np.array(points) @ x[:3, :3].T + x[:3, 3]
        print(i, name, pts.min(axis=0).round(3), pts.max(axis=0).round(3))
        if i == 13:
            for xx in np.arange(0.5, 0.94, 0.02):
                a = pts[(pts[:, 1] >= xx) & (pts[:, 1] < (xx + 0.02))]
                if len(a):
                    print(a.min(axis=0).round(3), a.max(axis=0).round(3))
        if i == 46:
            for xx in np.arange(0, 0.41, 0.05):
                a = pts[(pts[:, 0] >= xx) & (pts[:, 0] < (xx + 0.05))]
                if len(a):
                    print(a.min(axis=0).round(3), a.max(axis=0).round(3))
    for j in n.get("children", []):
        walk(j, x)


for v in doc["scenes"][0]["nodes"]:
    walk(v, np.eye(4))
