# SPDX-License-Identifier: GPL-3.0-only
"""Shared component contract in Blender axes, mm. Godot converts once at the boundary."""

import hashlib
import io
import json
import os
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def from_glb(path):
    raw = path.read_bytes()
    assert raw[:4] == b"glTF"
    offset = 20 + int.from_bytes(raw[12:16], "little")
    doc = json.loads(raw[20:offset])
    images = {}
    for entry in doc["images"]:
        v = doc["bufferViews"][entry["bufferView"]]
        start = offset + 8 + v.get("byteOffset", 0)
        images[entry["name"]] = np.array(
            Image.open(io.BytesIO(raw[start : start + v["byteLength"]]))
        )
    packed = images["Metallic-Roughness"][72, 128, 1:3] / 255
    assert np.allclose(packed, [0.26, 0.62], atol=0.01), packed
    assert (
        images["Base Color"].shape[:2] == (256, 256)
        and images["Normal"][72, 128, 2] > 220
    )
    parents = {}
    for n in doc["nodes"]:
        for child in n.get("children", []):
            parents[doc["nodes"][child]["name"]] = n["name"]
    rows = {}
    for n in doc["nodes"]:
        key = n["extras"]["component_id"]
        assert key == n["name"] and key not in rows
        # Orientation conversion from glTF Y-up into the contract frame.
        assert "matrix" not in n and np.allclose(n.get("scale", [1, 1, 1]), 1)
        qx, qz, qny, qw = n.get("rotation", [0, 0, 0, 1])
        x, z, ny = n.get("translation", [0, 0, 0])
        row = {
            "parent": parents.get(key),
            "rotation_xyzw": [qx, -qny, qz, qw],
            "translation_mm": np.round(np.array([x, -ny, z]) * 1000, 5).tolist(),
        }
        if "mesh" in n:
            prim = doc["meshes"][n["mesh"]]["primitives"][0]
            box = doc["accessors"][prim["attributes"]["POSITION"]]
            dims = np.subtract(box["max"], box["min"])[[0, 2, 1]] * 1000
            row.update(
                material=doc["materials"][prim["material"]]["name"],
                dimensions_mm=dims.tolist(),
            )
        rows[key] = row
    return rows


def analyze(cad):
    results = {}
    for key, item in cad.items():
        mesh = trimesh.Trimesh(item["vertices_mm"], item["faces"], process=False)
        assert (
            mesh.is_volume
            and mesh.is_winding_consistent
            and mesh.nondegenerate_faces().all()
        )
        assert mesh.euler_number == {"Tube": 0, "Bracket": -2}[key]
        results[key] = {"euler": mesh.euler_number, "volume_mm3": mesh.volume}
        if key == "Tube":
            # Plane normal tangent to the circular centreline at half travel.
            a = 2**-0.5
            center = np.array([35 * a, 35 * (1 - a), 0])
            section = mesh.section([a, a, 0], center)
            radii = sorted(
                float(np.median(np.linalg.norm(line - center, axis=1)))
                for line in section.discrete
            )
            assert np.allclose(radii, [4.5, 6], atol=0.03)
            results[key].update(radii_mm=radii, wall_mm=radii[1] - radii[0])
        else:
            assert np.allclose(mesh.extents, [100, 48, 8])
            rings = mesh.section([0, 0, 1], [0, 0, 4]).discrete
            holes = [line for line in rings if np.ptp(line[:, 0]) < 15]
            centers = sorted(
                (line[:, 0].min() + line[:, 0].max()) / 2 for line in holes
            )
            assert np.allclose(centers, [-34, 34], atol=0.01)
            results[key].update(hole_centers_mm=centers)
    return results


def build(out):
    cad = json.loads((out / "cad.json").read_text())
    rows = from_glb(out / "rig2.glb")
    coarse = from_glb(out / "rig1.glb")
    assert (
        set(rows)
        == set(coarse)
        == {
            "Rig",
            "Bracket",
            "Tube",
            "Swivel",
            "Outlet",
            "Fastener",
            "Cable",
            "Panel",
            "Decal",
        }
    )
    for key, row in rows.items():
        for field in ("parent", "translation_mm", "rotation_xyzw", "material"):
            assert row.get(field) == coarse[key].get(field)
        row.update(
            id=key,
            name=key,
            confidence="synthetic",
            uncertainty_mm=None,
            source="cad.py" if key in cad else "fixture.py",
        )
        if key in cad:
            row.update(cad[key]["properties"])
            row["collision"] = "static_triangle_surface"
            row["attachments"] = list(cad[key]["attachments_mm"])
            for name, pos in cad[key]["attachments_mm"].items():
                assert rows[name]["parent"] == key and np.allclose(
                    rows[name]["translation_mm"], pos, atol=0.0001
                )
    assert rows["Swivel"]["parent"] == "Bracket" and rows["Tube"]["parent"] == "Swivel"
    assert rows["Panel"]["parent"] == "Rig" and rows["Decal"]["parent"] == "Panel"
    assert rows["Cable"]["parent"] == "Bracket" and rows["Bracket"]["parent"] == "Rig"
    rows["Swivel"].update(axis=[0, 0, 1], joint="revolute", travel_deg=[-20, 20])
    rows["Tube"]["damage"] = {
        "region": "Tube",
        "detach_at": "Swivel",
        "geometry": "rig1.glb#Tube",
    }
    rows["Panel"]["damage"] = {
        "region": "Panel",
        "geometry": "rig1.glb#Panel",
        "retain": ["Decal"],
        "probe_files": ["Panel.damage.res", "Decal.damage.res"],
    }
    rows["Panel"]["collision"] = "static_triangle_surface"
    assert np.allclose(rows["Swivel"]["translation_mm"], [-34, 0, 16], atol=0.0001)
    assert np.allclose(rows["Outlet"]["translation_mm"], [35, 35, 0], atol=0.0001)
    assembly = {
        "version": 1,
        "units": "mm",
        "axes": "X left, -Y forward, Z up",
        "origin": "bracket lower face centre",
        "components": rows,
        "sha256": {
            p: digest(out / p)
            for p in ["cad.json", "master.blend", "rig1.glb", "rig2.glb"]
        },
    }
    (out / "components.json").write_text(json.dumps(assembly, indent=2))
    (out / "sections.json").write_text(json.dumps(analyze(cad), indent=2))


if __name__ == "__main__":
    build(Path(os.environ["OUT"]))
