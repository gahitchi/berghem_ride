# SPDX-License-Identifier: GPL-3.0-only
"""Cross-check the exported hierarchy and texture bindings before reviewing renders."""

import json
from pathlib import Path


def read(cycle):
    raw = Path(f"assets/moto{cycle:02}/ZT125-U.glb").read_bytes()
    assert raw[:4] == b"glTF" and int.from_bytes(raw[8:12], "little") == len(raw)
    return json.loads(raw[20 : 20 + int.from_bytes(raw[12:16], "little")])


def rig(g):
    nodes = g["nodes"]
    parent = {i: n["name"] for n in nodes for i in n.get("children", [])}
    return {
        n["name"]: (parent.get(i), {k: v for k, v in n.items() if k != "children"})
        for i, n in enumerate(nodes)
        if "mesh" not in n
    }


old, new = read(1), read(2)
assert rig(old) == rig(new)
print(len(rig(new)), "non-mesh nodes with matching names, parents and local transforms")
paint = set()
for mesh in new["meshes"]:
    for p in mesh["primitives"]:
        mat = new["materials"][p["material"]]
        base = mat["pbrMetallicRoughness"]
        if mat["name"].startswith("Enamel "):
            assert "baseColorTexture" in base
            paint.add(mat["name"])
        for src in (mat, base):
            for key, texture in src.items():
                if key.endswith("Texture"):
                    assert (
                        texture.get("texCoord", 0) == 0
                        and "TEXCOORD_0" in p["attributes"]
                    ), mat["name"]
assert len(paint) == 6
print("UV0 on all textured primitives, including", sorted(paint))
