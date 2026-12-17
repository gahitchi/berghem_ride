# SPDX-License-Identifier: GPL-3.0-only
"""Bind a complete matched review to the generation, native run and source hashes."""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from geo.archive import digest
from tools.c04.viale import PARENT, SHA, pinned


def load(path):
    return json.loads(path.read_bytes())


def check(value, why):
    if not value:
        raise ValueError(why)


def profile(folder, manifest, *, expected_screens=22):
    check(
        (folder / "manifest.sha256").read_text().strip() == manifest, "capture source"
    )
    log = (folder / "renderer.log").read_text()
    check("ERROR" not in log and "Forward+" in log and "4.4.1" in log, "renderer")
    cameras = [row for row in log.splitlines() if "vfov=" in row]
    screens = {}
    for row in cameras:
        path = folder / (row.split()[0] + ".png")
        with Image.open(path) as im:
            check(im.size == (1920, 1080), "screen size")
            im.verify()
        screens[path.name] = digest(path)
    live = folder.name == "live"
    check(len(screens) == (0 if live else expected_screens), "incomplete capture")
    raw = load(folder / "metrics.json")
    ms = np.asarray(raw["ms"])
    check(raw["resolution"] == [1920, 1080] and np.all(ms > 0), "metrics")
    if live:
        check(
            len(ms) == 300
            and raw["ticks_per_frame"] == 4
            and raw["displacement_m"] > 1.5,
            "live launch",
        )
    return cameras, {
        "frames": len(ms),
        "fps": 1000 / ms.mean(),
        "mean_ms": ms.mean(),
        "p95_ms": np.percentile(ms, 95),
        "p99_ms": np.percentile(ms, 99),
        "gpu": raw["gpu"],
        "godot_peak_bytes": raw["peak_bytes"],
        **(
            {"displacement_m": raw["displacement_m"], "ticks_per_frame": 4}
            if live
            else {"peak_draws": raw["max_draws"]}
        ),
        "metrics_sha256": digest(folder / "metrics.json"),
        "captures": screens,
    }


def review(pkg, native, folder, dest):
    root = pkg.parent
    manifest = digest(pkg / "manifest.json")
    m = load(pkg / "manifest.json")
    pinned(PARENT / "manifest.json", SHA)
    pinned(pkg / "viale.json", m["viale_receipt_sha256"])
    site = load(pkg / "viale.json")
    check(site["parent"] == SHA and not m["production_admitted"], "preview parent")
    for part in m["parts"]:
        pinned(pkg / part["id"] / "mesh.brmesh", part["payload_sha256"])
        pinned(pkg / part["id"] / "street-material-preview.glb", part["street_sha256"])
    pinned(pkg / "funicolare-bassa.glb", m["departure_sha256"])
    pinned(pkg / "castle-facades.brmesh", m["castle_facade_sha256"])
    for filename, h in site["references"].items():
        pinned(root / "refs" / filename, h)
    layers = [
        "architecture",
        "lower",
        "terraces",
        "upper",
        "streetscape",
        "grove",
        "gardens",
    ]
    for k in layers:
        pinned(pkg / ("viale-" + k + ".glb"), m["viale_" + k + "_sha256"])
    run = load(native / "results.json")
    impacts = load(native / "impacts.json")
    check(manifest == run["manifest"] == impacts["manifest"], "session mix")
    check(run["same_trace"] and run["trace"] == digest(native / "ride.jsonl"), "trace")
    check(impacts["added_faces"] == site["collision"]["added"], "collider count")
    for name, p in impacts["max_outward_chassis_travel"].items():
        check(p["candidate_m"] < p["accepted_m"], name)
    smoke = root / (pkg.name + "-smoke.log")
    lines = smoke.read_text().splitlines()
    probes = [
        json.loads(line.split(" ", 1)[1])
        for line in lines
        if line.startswith("C04_NATIVE_GROUND_PROBES ")
    ]
    check(
        json.loads(lines[-1])["passed"]
        and len(probes) == 13
        and all(not row["misses"] for row in probes),
        "native smoke",
    )
    oldcams, old = profile(folder / "accepted", SHA)
    newcams, new = profile(folder / "candidate", manifest)
    check(
        oldcams == newcams
        and old["gpu"] == new["gpu"]
        and old["frames"] == new["frames"],
        "unmatched",
    )
    _, live = profile(folder / "live", manifest)
    check(live["gpu"] == new["gpu"], "GPU mismatch")
    movie = load(folder / "film.json")["streams"][0]
    film = folder / "film"
    check(
        (film / "manifest.sha256").read_text().strip() == manifest
        and "ERROR" not in (film / "renderer.log").read_text(),
        "film source",
    )
    check(
        int(movie["nb_frames"]) == new["frames"] - 1
        and abs(float(movie["duration"]) * 10 - int(movie["nb_frames"])) < 0.1,
        "trace length",
    )
    fits = load(root / "cameras/fits.json")
    result = {
        "manifest": manifest,
        "owner_accepted": False,
        "parent": SHA,
        "package": str(pkg),
        "generation": m["viale_receipt_sha256"],
        "layers": {k: site[k] for k in layers},
        "surface": site["surface"],
        "counts": dict(
            site["counts"],
            trees=len(site["trees"]),
            frontages=len(site["detailed_edges"]),
            volumes=len({e[0] for e in site["detailed_edges"]}),
        ),
        "camera_fits": fits,
        "sources": load(root / "refs/sources.json"),
        "references": site["references"],
        "native": run,
        "cycle06_comparison": impacts,
        "smoke_sha256": digest(smoke),
        "native_ground_samples": sum(row["samples"] for row in probes),
        "rendering": "1920x1080 Godot 4.4.1 Forward+ Vulkan, uncapped, 90 warmup, 0-810m cockpit trace replay, physics paused",
        "accepted": old,
        "candidate": new,
        "live_departure": live,
        "movie": dict(movie, sha256=digest(film / "ride.mp4")),
    }
    with dest.open("x") as f:
        json.dump(result, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
    with (folder / "index.html").open("xb") as f:
        f.write(Path(__file__).with_name("viale_review.html").read_bytes())


if __name__ == "__main__":
    review(*map(Path, sys.argv[1:]))
