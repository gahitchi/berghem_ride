# SPDX-License-Identifier: GPL-3.0-only
"""Isolated test coupons. All construction coordinates are millimetres."""

import json
import math
import sys
from pathlib import Path

import build123d as cad
import numpy as np
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepTools import BRepTools
from OCP.GProp import GProp_GProps


def bracket(width=100, depth=48, thickness=8, pitch=68, bore=10, radius=6):
    assert width > pitch + bore and depth > bore and pitch > bore > 0
    blank = cad.extrude(cad.Rectangle(width, depth), amount=thickness)
    blank = cad.fillet(blank.edges().filter_by(cad.Axis.Z), radius)
    for x in (-pitch / 2, pitch / 2):
        blank -= cad.Pos(x, 0, thickness / 2) * cad.Cylinder(bore / 2, thickness + 2)
    return blank


def tube(bend=35, outer=6, wall=1.5):
    assert bend > outer > wall > 0
    path = cad.CenterArc((0, bend), bend, -90, 90)
    annulus = cad.Plane.YZ * (cad.Circle(outer) - cad.Circle(outer - wall))
    return cad.sweep(annulus, path=path)


def properties(part, density):
    # Unit volumetric density in model space. GProp inertia is about the COM.
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(part.wrapped, p, 1e-10)
    m = p.MatrixOfInertia()
    inertia = (
        np.array([[m.Value(i, j) for j in (1, 2, 3)] for i in (1, 2, 3)])
        * density
        * 1e-15
    )
    assert np.linalg.eigvalsh(inertia).min() > 0
    return {
        "volume_mm3": p.Mass(),
        "density_kg_m3": density,
        "mass_kg": p.Mass() * density * 1e-9,
        "com_mm": list(p.CentreOfMass().Coord()),
        "inertia_kg_m2": inertia.tolist(),
    }


def mesh(part, chord, angle):
    BRepTools.Clean_s(part.wrapped)
    vertices, triangles = part.tessellate(chord, angle)
    # OCCT returns per-face vertices. Weld only coincident seams of this part.
    points, indices = np.unique(
        np.round([tuple(v) for v in vertices], 6), axis=0, return_inverse=True
    )
    faces = indices.reshape(-1)[np.asarray(triangles)]
    return {
        "vertices_mm": points.tolist(),
        "faces": faces.tolist(),
        "tolerance": [chord, angle],
    }


def qualify(out):
    out.mkdir(exist_ok=True, parents=True)
    base, elbow = bracket(), tube()
    turned = cad.revolve(
        cad.Plane.XZ * (cad.Pos(4, 4) * cad.Rectangle(4, 8)), axis=cad.Axis.Z
    )
    bevel = cad.chamfer(turned.edges().filter_by(cad.GeomType.CIRCLE), 0.4)
    taper = cad.loft([cad.Circle(5), cad.Pos(Z=9) * cad.Circle(3)])
    assert 0 < bevel.volume < turned.volume and abs(taper.volume - 147 * math.pi) < 1e-4
    expected = [
        (100 * 48 - (4 - math.pi) * 36 - 50 * math.pi) * 8,
        math.pi * (36 - 4.5**2) * 35 * math.pi / 2,
    ]
    data = {}
    for part, name, rho, reference in zip(
        [base, elbow], ["Bracket", "Tube"], [2700, 7850], expected
    ):
        part.label = name
        stats = properties(part, rho)
        assert math.isclose(stats["volume_mm3"], reference, rel_tol=1e-6)
        for ext, write, read in [
            ("step", cad.export_step, cad.import_step),
            ("brep", cad.export_brep, cad.import_brep),
        ]:
            file = str(out / f"{name}.{ext}")
            write(part, file)
            result = read(file)
            assert BRepCheck_Analyzer(result.wrapped).IsValid()
            error = abs(properties(result, rho)["volume_mm3"] - reference)
            assert error < 0.01, (name, ext, error)
            stats[ext + "_error_mm3"] = error
        coarse = mesh(part, 0.2, 0.55)
        fine = mesh(part, 0.04, 0.18)
        stats["triangles"] = [len(item["faces"]) for item in (coarse, fine)]
        assert stats["triangles"][1] > stats["triangles"][0]
        data[name] = dict(**fine, properties=stats)
    cad.RigidJoint("Swivel", base, cad.Location((-34, 0, 16)))
    cad.RigidJoint("Fastener", base, cad.Location((34, 0, 8)))
    cad.RigidJoint("Outlet", elbow, cad.Location((35, 35, 0)))
    for component in (base, elbow):
        data[component.label]["attachments_mm"] = {
            k: list(j.location.position) for k, j in component.joints.items()
        }
    elbow.location = base.joints["Swivel"].location
    assembly = cad.Compound(label="Rig", children=[base, elbow])
    cad.export_step(assembly, str(out / "Rig.step"))
    check = cad.import_step(str(out / "Rig.step"))
    assert {p.label for p in check.children} == {"Bracket", "Tube"}
    assert len(check.solids()) == 2
    for child in check.children:
        expected_location = (-34, 0, 16) if child.label == "Tube" else (0, 0, 0)
        position = list(child.location.position)
        assert np.allclose(position, expected_location, atol=1e-6), position
        data[child.label]["assembly_mm"] = position
    for name, item in data.items():
        print(name, json.dumps(item["properties"]))
    (out / "cad.json").write_text(json.dumps(data, separators=(",", ":")))


if __name__ == "__main__":
    qualify(Path(sys.argv[1]))
