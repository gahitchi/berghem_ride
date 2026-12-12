# SPDX-License-Identifier: GPL-3.0-only
"""Test the reconstructed C04 ground with the existing powered Jolt rider."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
import shapely
from shapely.geometry import LineString
from shapely.strtree import STRtree

from geo.world_mesh import decode
from tools.c04 import native_crossings as crossing, ride_session, street_preview as street
from tools.c04.integrated_terrain import local, mesh_arrays, paved_classes, source_layer, write_json

TICKS = 24000
# An inspection trajectory through the named DBGT/OSM road corridors. The
# bends through the junction and roundabout use the paved surface; the gate
# segment follows the mapped vehicle passage. Exact footprint checked below.
COURSE = np.array([
    ride_session.SPAWN[:2], [150, 96.1], [143, 93.7], [135.19, 92.17], [131.56, 90.3],
    [123.05, 85.09], [119.6, 81.6], [116.1, 79.4], [112, 80], [107.5, 82.4],
    [98.17, 87.23], [77.6, 96.46], [70, 99.98], [61.3, 104.38],
])


def native_trace(runner, mesh, output, name, ticks, speed, spawn, flags=()):
    trace = output / (name + ".jsonl")
    args = [str(runner.resolve()), str(mesh.resolve()), str(ticks), str(speed), "--lean-assist", "--every-tick",
            "--require-all-triangles", "--road-spawn=" + ",".join(map(str, spawn)), *flags]
    with trace.open("x") as out, (output / (name + ".stderr")).open("x") as err:
        subprocess.run(args, stdout=out, stderr=err, timeout=60, check=True)
    if trace.stat().st_size > 96 * 1024 * 1024:
        raise ValueError(f"{name} trace budget exceeded")
    with trace.open() as file:
        return [json.loads(row) for row in file]


def assess_route(rows, line, road, labels):
    if len(rows) != TICKS + 1 or any(row["tick"] != i for i, row in enumerate(rows)):
        raise ValueError("incomplete native route trace")
    riding = rows[601:]
    pos = np.array([r["position"] for r in riding])
    route = [r["route"] for r in riding]
    offset = max(abs(r["offset_m"]) for r in route)
    contact = np.array([[w["contact"] for w in r["wheels"]] for r in riding])
    gaps = []
    offroad = 0
    for i in range(2):
        seq = np.flatnonzero(np.r_[True, contact[:, i], True])
        gaps.append(int(np.diff(seq).max() - 1))
        wheel = [r["wheels"][i] for r in riding if r["wheels"][i]["contact"]]
        for w in wheel:
            j = w["contact_triangle"]
            if not (w["contact_surface"] == 1 and 0 <= j < len(labels) and labels[j] == "road"):
                offroad += 1
        coords = np.array([w["point"] for w in wheel])[:, [0, 2]]
        offroad += int(np.sum(~shapely.covers(road, shapely.points(coords))))
    speed = np.linalg.norm(rows[-1]["linear_velocity"])
    rotations = np.array([r["rotation_xyzw"] for r in riding])
    upright_y = float(np.min(1 - 2 * (rotations[:, 0]**2 + rotations[:, 2]**2)))
    gate_center = np.array([87.885, 91.845])
    gate_i = int(np.argmin(np.linalg.norm(pos[:, [0, 2]] - gate_center, axis=1)))
    gate_offset = float(np.linalg.norm(pos[gate_i, [0, 2]] - gate_center))
    gates = {
        "course_stop_within_2m": bool(route[-1]["stop"] and route[-1]["remaining_m"] <= 2),
        "stopped_below_0_1m_s": bool(speed < .1),
        "gate_crossing_with_both_wheels_supported": bool(gate_offset < .5 and contact[gate_i].all()),
        "each_wheel_99_percent_supported": bool(contact.mean(0).min() >= .99),
        "no_contact_gap_over_quarter_second": max(gaps) <= 60,
        "upright_within_30_degrees": upright_y >= np.cos(np.pi / 6),
        "contacts_in_road_footprint": offroad == 0,
        "chassis_near_course": offset <= .75,
    }
    return {"gates": {key: bool(value) for key, value in gates.items()}, "passed": all(gates.values()),
            "course_length_m": line.length, "covered_m": route[-1]["along_m"],
            "wheel_contact_fraction": contact.mean(0).tolist(), "longest_loss_ticks": gaps,
            "offroad_contacts": offroad, "maximum_lateral_offset_m": offset, "gate_center_offset_m": gate_offset,
            "minimum_chassis_up_y": upright_y, "final_speed_m_s": float(speed)}


def assess_crossings(args, mesh, data):
    unions = data[-1]
    dbgt = args.reference / "dbgt-reference.gpkg"
    osm = args.reference / "osm-reference.gpkg"
    street.pinned(dbgt, street.DBGT, 8 * 1024 * 1024)
    street.pinned(osm, street.OSM, 4 * 1024 * 1024)
    structures = [g for layer in ("dbgt_UN_VOL", "dbgt_MU_DIV_MU_DIV_SUP")
                  for g, _ in source_layer(dbgt, layer, street.CORE.bounds)]
    structures.extend(g for g, p in source_layer(osm, "osm_buildings", street.CORE.bounds)
                      if p["osm_id"] in (32708443, 79172234))
    mask = shapely.union_all([unions["conflict"], *[shapely.force_2d(local(g)) for g in structures]])
    geometry = (*data, mask)
    result = {}
    for case in crossing.CASES:
        name = f"{case[0]}-to-{case[1]}"
        try:
            record = crossing.validate_corridor(case, geometry)
            rows = native_trace(args.runner, mesh, args.output, name, crossing.TICKS, crossing.SPEED, case[2] + case[3])
            record.update(crossing.analyze(rows, case, geometry))
        except (ValueError, subprocess.SubprocessError) as error:
            record = {"passed": False, "error": str(error)}
        result[name] = record
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "reference", "session", "runner", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((args.session / "manifest.json").read_text())
    if manifest["kind"] != ride_session.RECONSTRUCTED_KIND:
        raise ValueError("expected reconstructed terrain session")
    path = args.session / "mesh.brmesh"
    raw = ride_session.read(path, manifest["payload_sha256"])
    vertices, faces = mesh_arrays(decode(raw))
    ground = faces[:manifest["native_probe_count"]]
    labels, _ = paved_classes(args.source, ground)
    triangles = vertices[ground[:, :3]]
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    polys = shapely.polygons(triangles[:, :, [0, 2]])
    unions = {label: shapely.union_all(polys[labels == label]) for label in set(labels)}
    road = unions["road"]
    report = {"payload_sha256": manifest["payload_sha256"], "courses": {}, "production_admitted": False}
    for name, course in (("toward-gate", COURSE), ("toward-junction", COURSE[::-1])):
        line = LineString(course)
        if not road.covers(line.buffer(.5, cap_style="flat")):
            raise ValueError(f"{name} route is outside the mapped driving surface")
        heading = np.array(ride_session.SPAWN[2:]) if name == "toward-gate" else (course[1] - course[0])
        heading /= np.linalg.norm(heading)
        route_file = args.output / (name + ".txt")
        np.savetxt(route_file, course, fmt="%.16g")
        rows = native_trace(args.runner, path, args.output, name, TICKS, 0, np.r_[course[0], heading],
                            ("--powered-cycle", "--track-path=" + str(route_file.resolve())))
        report["courses"][name] = assess_route(rows, line, road, labels)
    report["surface_crossings"] = assess_crossings(args, path, (raw, labels, triangles, normals, polys, STRtree(polys), unions))
    report["passed"] = all(row["passed"] for group in (report["courses"], report["surface_crossings"]) for row in group.values())
    write_json(args.output / "qualification.json", report)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
