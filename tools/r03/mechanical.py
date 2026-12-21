# SPDX-License-Identifier: GPL-3.0-only
"""ZT125-U candidate hardware, local Z axes and mm. See evidence notes before use."""

import base64, gzip, hashlib, json, math, sys
from pathlib import Path
import build123d as c
from OCP.BRepCheck import BRepCheck_Analyzer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "moto03"))
from cad import mesh, properties


def turned(profile):
    return c.revolve(c.Plane.XZ * c.Polygon(*profile, align=None), axis=c.Axis.Z)


def sleeve(r, i, l, b=0.3):
    assert i < r - b and 0 < b < l / 2
    return turned(
        [
            (i, -l / 2),
            (r - b, -l / 2),
            (r, b - l / 2),
            (r, l / 2 - b),
            (r - b, l / 2),
            (i, l / 2),
        ]
    )


def radial(r, a):
    return c.Pos(r * math.cos(math.radians(a)), r * math.sin(math.radians(a)))


def rotor(outer, web, pitch, count):
    # Five radiused ears merge into the ring. Clock to the saved casting pattern.
    blank = c.Cylinder(outer, 4.5) - c.Cylinder(web, 7)
    holes = []
    for i in range(5):
        a = 90.811 + 72 * i
        blank += radial(pitch + 4, a) * c.Cylinder(16, 4.5)
        holes.append(radial(pitch, a) * c.Cylinder(5.125, 7))
    edges = [
        e
        for e in blank.edges().filter_by(c.Axis.Z)
        if abs(math.hypot(e.center().X, e.center().Y) - web) < 0.01
    ]
    if edges:
        blank = c.fillet(edges, 6)
    for i in range(count):
        for delta, depth in [(0, 9), (0.48, 19)]:
            holes.append(
                radial(outer - depth, 360 * (i + delta) / count) * c.Cylinder(4.35, 7)
            )
    return blank.cut(*holes)


def plate():
    # Saved F58 cheek stations in the swing pivot frame. Through bores at existing fasteners.
    outline = [
        (-23, -89),
        (23, -89),
        (41, -54),
        (41, 41),
        (21, 111),
        (6, 126),
        (-29, 126),
        (-57, 116),
        (-57, 93),
        (-23, 89),
    ]
    p = c.extrude(c.Polygon(*outline, align=None), amount=8, both=True)
    p = c.fillet(p.edges().filter_by(c.Axis.Z), 5)
    for y, z, r in [(0, 0, 12.1), (-47, 106, 5.25), (13, -34, 5.25), (0, 37, 4.25)]:
        p -= c.Pos(y, z) * c.Cylinder(r, 20)
    return c.chamfer(
        p.edges().filter_by(c.GeomType.CIRCLE).filter_by_position(c.Axis.Z, 7.99, 8.01),
        0.45,
    )


def piston():
    body = turned(
        [
            (0, 14),
            (25.3, 14),
            (25.91, 13.4),
            (25.91, 11),
            (24, 11),
            (24, 10),
            (25.91, 10),
            (25.91, 8),
            (24, 8),
            (24, 7),
            (25.91, 7),
            (25.91, 5),
            (23.8, 5),
            (23.8, 3),
            (25.91, 3),
            (25.91, -15),
            (25, -16),
            (21, -16),
            (21, 10),
            (0, 10),
        ]
    )
    for side in (-1, 1):
        body += c.Pos(side * 15, 0, 0) * c.Cylinder(10.3, 13, rotation=(0, 90, 0))
    return body - c.Cylinder(7.05, 60, rotation=(0, 90, 0))


def parts():
    yield "front_disc", rotor(150, 118, 108.5, 25), 7800
    yield "rear_disc", rotor(115, 84, 74.65, 20), 7800
    yield "pivot_plate", plate(), 2700
    yield "pivot_shaft", sleeve(12, 6, 260), 7850
    yield "pivot_bush", sleeve(21, 12.1, 49), 7850
    yield "front_spindle", sleeve(8.5, 4, 240), 7850
    yield "rear_spindle", sleeve(10, 5, 252), 7850
    for axle, r in [("front", 8.5), ("rear", 10)]:
        yield axle + "_bearing", sleeve(19.95, r + 0.04, 12), 7850
        yield axle + "_distance_tube", sleeve(12, r + 0.2, 75), 7850
    yield (
        "hub",
        turned(
            [
                (20, -51),
                (29, -51),
                (34, -43),
                (35, -33),
                (49, -22),
                (49, 22),
                (35, 33),
                (31, 48),
                (20, 48),
                (20, 36),
                (14, 36),
                (14, -39),
                (20, -39),
            ]
        ),
        2700,
    )
    yield "fork_outer", sleeve(25, 20, 416, 0.7), 2700
    yield "fork_inner", sleeve(18.5, 15, 330), 7850
    yield "shock_eye", sleeve(20, 9, 34, 0.9), 2700
    yield "eye_bush", sleeve(9, 5.1, 34), 7850
    yield "damper", sleeve(23, 10.5, 171, 1), 2700
    yield "liner", sleeve(29, 26, 112), 7200
    yield "piston", piston(), 2700
    yield "pin", sleeve(7, 4.5, 47), 7850
    yield "compression_ring", sleeve(25.98, 24.1, 0.94, 0.06), 7700
    yield "oil_ring", sleeve(25.98, 23.9, 1.9, 0.12), 7700


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True, parents=True)
    data = {
        "source": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "parts": {},
    }
    for key, p, density in parts():
        assert BRepCheck_Analyzer(p.wrapped).IsValid() and len(p.solids()) == 1, key
        stats = properties(p, density)
        for ext, write, read in [
            ("step", c.export_step, c.import_step),
            ("brep", c.export_brep, c.import_brep),
        ]:
            f = str(folder / (key + "." + ext))
            write(p, f)
            chk = read(f)
            assert BRepCheck_Analyzer(chk.wrapped).IsValid()
            stats[ext + "_error_mm3"] = abs(chk.volume - p.volume)
            assert stats[ext + "_error_mm3"] < 0.01, key
        shape = mesh(p, 0.04, 0.16 if "disc" not in key else 0.25)
        print(key, round(p.volume, 2), len(shape["faces"]), flush=True)
        data["parts"][key] = dict(**shape, properties=stats)
    buf = gzip.compress(json.dumps(data, separators=(",", ":")).encode(), mtime=0)
    (folder / "solids.json.gz").write_bytes(buf)
    print("TRANSFER", hashlib.sha256(buf).hexdigest())
    for i in range(0, len(buf), 4500):
        print("ZT03", i, base64.b64encode(buf[i : i + 4500]).decode())
