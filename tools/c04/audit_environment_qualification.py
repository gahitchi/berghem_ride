# SPDX-License-Identifier: GPL-3.0-only
"""Read-only terrain and contact measurements for Environment Realism Pass 01."""

from collections import Counter, defaultdict
import json

import numpy as np
import shapely
import trimesh

from tools.c04.collision_condition import height
from tools.c04.corridor_hills import load_parts
from tools.c04.qualify_environment import BATCH, CANDIDATE, MANIFEST_SHA, verify
from tools.c04.roadside_corridor import routes
from tools.c04.roadside_pass import verified_scene


def ground_join_edges(parts):
    """Compare geometrically identical plan edges at native part joins."""
    plan = defaultdict(list)
    for row, vertices, faces in parts:
        ground = faces[:row["ground_count"], :3]
        edges = np.sort(ground[:, [[0, 1], [1, 2], [2, 0]]], axis=2)
        used = Counter(map(tuple, edges.reshape(-1, 2)))
        for indices, uses in used.items():
            if uses != 1:
                continue
            ends = vertices[list(indices)][:, [0, 2, 1]]
            first, second = sorted(map(tuple, ends))
            if first[:2] != second[:2]:
                plan[(first[:2], second[:2])].append((row["id"], (first[2], second[2])))
    shared = {edge: uses for edge, uses in plan.items() if len({part for part, _ in uses}) > 1}
    mismatch = sum(len({levels for _, levels in uses}) > 1 for uses in shared.values())
    return {
        "shared_xy_edges": len(shared),
        "shared_xy_edges_with_different_endpoint_levels": mismatch,
        "colle_aperto_to_apron_edges": sum(
            {"colle-aperto", "colle-aperto-apron"} <= {part for part, _ in uses}
            for uses in shared.values()),
    }


class Ground:
    def __init__(self, triangles):
        projectable = abs(trimesh.triangles.cross(triangles)[:, 1]) > 1e-8
        self.triangles = triangles[projectable]
        self.tree = shapely.STRtree(shapely.polygons(self.triangles[:, :, [0, 2]]))

    def at(self, xy):
        i, j = self.tree.query(shapely.points(xy), predicate="covered_by")
        level = np.full(len(xy), -np.inf)
        np.maximum.at(level, i, height(self.triangles[j], xy[i]))
        level[~np.isfinite(level)] = np.nan
        return level


def terrain_profile(ground, background, origin, line):
    """Measure 0.5 m cross sections up to 12 m from the course centre."""
    station = line.project(shapely.Point(origin))
    downstream = line.interpolate(min(line.length, station + 2.0))
    upstream = line.interpolate(max(0.0, station - 2.0))
    direction = np.asarray(downstream.coords[0]) - np.asarray(upstream.coords[0])
    forward = direction / np.linalg.norm(direction)
    right = forward[::-1] * [-1, 1]
    offsets = np.linspace(-12, 12, 49)
    plane = origin + offsets[:, None] * right
    floor = ground.at(plane)
    behind = background.at(plane)
    steps = np.diff(floor)
    step_middle = (offsets[1:] + offsets[:-1]) * 0.5
    road_mid = (abs(step_middle) < 1.25) & np.isfinite(steps)
    bank = (abs(step_middle) >= 1.25) & np.isfinite(steps)
    covered_by_both = np.isfinite(behind) & np.isfinite(floor)
    overlap = behind[covered_by_both] - floor[covered_by_both]
    return {
        "local_xz_m": origin.tolist(),
        "station_on_source_line_m": station,
        "centre_y_m": floor[len(offsets) // 2],
        "near_axis_max_abs_cross_slope_pct": float(np.max(abs(steps[road_mid])) * 200),
        "off_axis_max_abs_half_metre_height_change_m": float(np.max(abs(steps[bank]))),
        "backdrop_overlap_samples": len(overlap),
        "backdrop_above_native_samples": int(np.count_nonzero(overlap > .05)),
        "profile": [[float(off), finite(native), finite(backdrop)]
                    for off, native, backdrop in zip(offsets, floor, behind)],
    }


def finite(value):
    return float(value) if np.isfinite(value) else None


def east_stop(ground):
    directory = BATCH / "retained-native/san-vigilio-east"
    summary = json.loads((directory / "summary.json").read_bytes())
    samples = []
    with (directory / "trajectory.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            rear = row["wheels"][1]
            if not rear["evaluated"] or rear["contact"]:
                continue
            wheel = np.asarray(rear["position"])
            speed = np.linalg.norm(np.asarray(row["linear_velocity"])[[0, 2]])
            level = ground.at(wheel[None, [0, 2]])[0]
            samples.append({"tick": row["tick"], "chassis_xz_m": [row["position"][i] for i in [0, 2]],
                            "rear_wheel_xz_m": wheel[[0, 2]].tolist(),
                            "ground_y_under_rear_wheel_m": finite(level), "horizontal_speed_m_s": float(speed),
                            "front_contact": row["wheels"][0]["contact"], "controls": row["controls"]})
    return {"longest_rear_gap_ticks": summary["longest_contact_gap_ticks"][1],
            "trace_interval_ticks": 24, "samples": samples}


def main():
    manifest_path = CANDIDATE / "manifest.json"
    verify(manifest_path, MANIFEST_SHA)
    manifest = json.loads(manifest_path.read_bytes())
    parts = load_parts(CANDIDATE, manifest)
    ground = Ground(np.concatenate([v[f[:row["ground_count"], :3]] for row, v, f in parts]))
    backdrop = verified_scene(CANDIDATE / "bergamo-terrain.glb", manifest["panorama_terrain_sha256"])
    background = Ground(np.concatenate([m.triangles for m in backdrop.geometry.values()]))
    cameras = json.loads((BATCH / "primary-corridor/review-cameras.json").read_bytes())
    lines = {info["name"]: line for info, line in routes(CANDIDATE)}
    stations = {"mura-san-giacomo": "viale_delle_mura", "colle-aperto-join": "largo_colle_aperto",
                "beltrami": "via_costantino_beltrami", "cavagnis-hairpin": "via_felice_cavagnis",
                "san-vigilio": "via_san_vigilio", "approach": "via_al_castello", "forecourt": "via_al_castello"}
    transects = {name: terrain_profile(ground, background, np.asarray(cameras[name]["eye"])[[0, 2]], lines[road])
                 for name, road in stations.items()}
    stop = east_stop(ground)
    if stop["samples"]:
        origin = np.asarray(stop["samples"][0]["chassis_xz_m"])
        transects["san-vigilio-east-terminal"] = terrain_profile(
            ground, background, origin, lines["via_san_vigilio_eastern_approach"])
    print(json.dumps({"manifest_sha256": MANIFEST_SHA, "native_part_edge_audit": ground_join_edges(parts),
                      "terrain_cross_sections": transects, "san_vigilio_east_terminal_stop": stop},
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
