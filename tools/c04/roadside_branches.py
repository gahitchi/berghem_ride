# SPDX-License-Identifier: GPL-3.0-only
"""Review retained side roads after the C04 primary corridor."""

import argparse
import json
from pathlib import Path
import shutil
import tempfile

import numpy as np
from osgeo import ogr
from scipy.ndimage import gaussian_filter1d
import shapely
from shapely.geometry import LineString

from geo.archive import digest
from tools.c04.corridor_ground import CELL, local
from tools.c04.corridor_hills import load_parts
from tools.c04.corridor_mura import floor_view, frame
from tools.c04.corridor_ride import run
from tools.c04.corridor_sources import ORIGIN, road_surface, write_json
from tools.c04.roadside_corridor import routes, visual_ground
from tools.c04.roadside_pass import pinned

EAST = "via_san_vigilio_eastern_approach"
PRIMARY = "33a5c604549e272911c9a391d025ee9d51cb2f06ed9980893dc7d87537db0492"
BRANCHES = {
    "beltrami-branch": "via_costantino_beltrami_branch",
    "cavagnis-branch": "via_felice_cavagnis_branch",
    "san-vigilio-belvedere": "via_san_vigilio_western_belvedere",
}


def branch_track(name, line, ground, road, part_ids):
    s = np.linspace(5., line.length - 7., 1 + int(np.ceil((line.length - 12) / .85)))
    coords, _ = frame(line, s)
    height = ground(coords)
    interior = road.buffer(-.44)
    fit = coords.copy()
    for sigma in (1.4, 2.4, 3.8):
        candidate = gaussian_filter1d(coords, sigma / (s[1] - s[0]), axis=0, mode="nearest")
        use = shapely.covers(interior, shapely.points(candidate))
        fit[use] = candidate[use]
    track = LineString(fit)
    if not interior.covers(track):
        raise ValueError(f"{name}: diagnostic line leaves surveyed pavement")
    heading = fit[2] - fit[0]
    heading /= np.linalg.norm(heading)
    x, z = np.floor(fit[0] / CELL).astype(int)
    tile = f"ground-{x:+d}-{z:+d}"
    if tile not in part_ids:
        raise ValueError(f"{name}: start part missing")
    return {"start_part": tile, "spawn": np.r_[fit[0], heading].tolist(), "section": name,
            "path_length_m": track.length, "minimum_mapped_edge_clearance_m": track.distance(road.boundary),
            "worst_sampled_grade": float(np.max(np.abs(np.diff(height) / np.diff(s)))),
            "points": fit.tolist()}


def build(base, output, dbgt, *, include_east=False):
    if output.exists():
        raise FileExistsError(output)
    pinned(base / "manifest.json", PRIMARY)
    manifest = json.loads((base / "manifest.json").read_bytes())
    pinned(dbgt, manifest["source_member_sha256"])
    geom = {info["name"]: line for info, line in routes(base)}
    keep = shapely.union_all([line for info, line in routes(base) if info["role"] == "primary"]).buffer(10.)
    names = {**BRANCHES, **({"san-vigilio-east": EAST} if include_east else {})}
    lines = {label: geom[name] for label, name in names.items()}
    active = shapely.union_all(list(lines.values())).buffer(8.5)
    ds = ogr.Open(str(dbgt))
    road, _ = road_surface(ds, shapely.transform(active.buffer(9.), lambda p: p * [1, -1] + ORIGIN[:2]), "AC_VEI")
    road = local(road)
    ground, _ = floor_view(load_parts(base, manifest))
    checks = json.loads((base / "corridor-roadside-pass.json").read_bytes())["preserved_payloads"]
    branch_cameras = {}
    diagnostics = {}
    with tempfile.TemporaryDirectory(prefix=".roadside-branches-", dir=output.parent) as temp:
        path = Path(temp) / "candidate"
        shutil.copytree(base, path, ignore=lambda root, _: {"manifest.json", "review-cameras.json"} if Path(root) == base else set())
        tiles = visual_ground(path, base, manifest, active, exclude=keep)
        for label, line in lines.items():
            track = branch_track(label, line, ground, road, {part["id"] for part in manifest["parts"]})
            diagnostics[label] = track
            manifest["review_starts"][label] = {key: track[key] for key in ("start_part", "spawn")}
            for span, position in (("entrance", 21.), ("interior", line.length * .60)):
                eye, focus = shapely.get_coordinates(shapely.line_interpolate_point(line, [position, position + 11.]))
                y0, y1 = ground(np.array([eye, focus]))
                branch_cameras[f"{label}-{span}"] = {"eye": [eye[0], float(y0) + 1.58, eye[1]],
                                                   "target": [focus[0], float(y1) + 1.20, focus[1]], "lens": 25}
            if label == "san-vigilio-east":
                diagnostics["san-vigilio-east-ascent"] = branch_track(
                    "san-vigilio-east-ascent", line.reverse(), ground, road,
                    {part["id"] for part in manifest["parts"]})
        for relative, expected in checks.items():
            pinned(path / relative, expected)
        write_json(path / "review-cameras.json", branch_cameras)
        write_json(path / "branch-tracks.json", diagnostics)
        report = {"baseline_manifest_sha256": PRIMARY,
                  "branches": {label: {"source_name": names[label], "length_m": line.length,
                                        **{k: v for k, v in diagnostics[label].items() if k != "points"}}
                               for label, line in lines.items()},
                  "deferred_east_branch_m": 0. if include_east else geom[EAST].length,
                  "ground_visuals": tiles, "scenery_files": [],
                  "track_sha256": digest(path / "branch-tracks.json"),
                  "production_admitted": False}
        write_json(path / "branch-roadside-pass.json", report)
        manifest["branch_roadside_pass_sha256"] = digest(path / "branch-roadside-pass.json")
        write_json(path / "manifest.json", manifest)
        path.rename(output)
    print(json.dumps(report, indent=2))


def ride(candidate, runner, output):
    receipt = json.loads((candidate / "branch-roadside-pass.json").read_bytes())
    pinned(candidate / "branch-tracks.json", receipt["track_sha256"])
    for label, track in json.loads((candidate / "branch-tracks.json").read_bytes()).items():
        run(candidate, runner, output / label, 120000, diagnostic=track, rider_steering=True)
        summary = json.loads((output / label / "summary.json").read_bytes())
        if not summary["completed"]:
            raise ValueError(f"{label} rider did not reach the diagnostic endpoint")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    b = sub.add_parser("build")
    b.add_argument("corridor", type=Path)
    b.add_argument("output", type=Path)
    b.add_argument("--dbgt", required=True, type=Path)
    b.add_argument("--include-east", action="store_true")
    r = sub.add_parser("ride")
    r.add_argument("candidate", type=Path)
    r.add_argument("output", type=Path)
    r.add_argument("--runner", required=True, type=Path)
    args = parser.parse_args()
    ogr.UseExceptions()
    if args.action == "build":
        build(args.corridor.resolve(), args.output.resolve(), args.dbgt.resolve(), include_east=args.include_east)
    else:
        ride(args.candidate.resolve(), args.runner.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()
