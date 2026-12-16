# SPDX-License-Identifier: GPL-3.0-only
"""Close the visually accepted review package without modifying it."""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from geo.archive import digest
from tools.c04.corridor_sources import write_json
from tools.c04.funicolare_ride import BASE, impact, pinned, runner

ROOT = Path("output/cycle06")
ACCEPTED = ROOT / "review"
HASH = "42f7f71d0f123ef80e52571cfa0a302c90121af48bcde52776b5fe1930a56c17"


def profile(folder):
    raw = json.loads((folder / "metrics.json").read_bytes())
    assert raw["resolution"] == [1920, 1080] and "4050" in raw["gpu"]
    frames = np.array(raw["ms"])
    assert len(frames) > 500 and np.all(frames > 0)
    return {
        "frames": len(frames),
        "gpu": raw["gpu"],
        "pixels": raw["resolution"],
        "mean_ms": float(frames.mean()),
        "fps": 1000 / float(frames.mean()),
        "p95_ms": float(np.percentile(frames, 95)),
        "p99_ms": float(np.percentile(frames, 99)),
        "peak_godot_bytes": raw["peak_bytes"],
        "peak_draws": raw["max_draws"],
        "sha256": digest(folder / "metrics.json"),
    }


def main(folder):
    pinned(ACCEPTED / "manifest.json", HASH)
    m = json.loads((ACCEPTED / "manifest.json").read_bytes())
    results = json.loads((ROOT / "qualification/results.json").read_bytes())
    assert results["manifest"] == HASH and results["same_trace"]
    pinned(runner, results["runner"])
    pinned(ROOT / "qualification/ride.jsonl", results["trace"])
    assert (folder / "manifest.sha256").read_text().strip() == HASH
    photos = {p.name: digest(p) for p in folder.glob("*.png")}
    assert all(
        Image.open(folder / (key + ".png")).size == (1920, 1080)
        for key in ["street", "rider", "approach", "entrance", "opposite"]
    )
    response = {}
    for x, d in [
        (3.7, 6.6),
        (4.34, 6.6),
        (5.08, 6.6),
        (7.9, 6.26),
        (8.64, 6.66),
        (10.75, 7.62),
    ]:
        response[f"{x},{d}"] = [impact(pkg, m, x, d) for pkg in (BASE, ACCEPTED)]
    data = {
        "owner_visual_acceptance": "2026-12-16",
        "manifest": HASH,
        "source_commit": "54339dff936f09adf23a82575d22d20c92c2b291",
        "native": results,
        "minimum_chassis_depth_before_after_m": response,
        "screenshots": photos,
        "profile": profile(folder),
        "scope": "Forward+ render replay, cockpit and motorcycle, 105 m, 90 warmup frames, disabled vsync",
        "visual_changes": False,
    }
    write_json(folder / "acceptance.json", data)
    print(response, data["profile"])


if __name__ == "__main__":
    main(Path(sys.argv[1]))


def record_closure(folder):
    pkg = ROOT / "accepted"
    native = json.loads((ROOT / "closure-native/results.json").read_bytes())
    original = json.loads((ROOT / "accepted-01/acceptance.json").read_bytes())
    assert (
        native["manifest"]
        == digest(pkg / "manifest.json")
        == (folder / "manifest.sha256").read_text().strip()
    )
    assert native["same_trace"] and native["impacts"]["bench"][1] > 3.83
    pinned(ROOT / "closure-native/ride.jsonl", original["native"]["trace"])
    for p in ACCEPTED.rglob("*.glb"):
        pinned(pkg / p.relative_to(ACCEPTED), digest(p))
    original["closure_native"] = native
    original["closure_profile"] = profile(folder)
    original["closure_photos"] = {p.name: digest(p) for p in folder.glob("*.png")}
    assert original["screenshots"].keys() == original["closure_photos"].keys()
    write_json(folder / "closure.json", original)
    print(original["closure_profile"])
