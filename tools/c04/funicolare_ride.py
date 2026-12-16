# SPDX-License-Identifier: GPL-3.0-only
"""Replay the checkpoint's continuous road-dynamics run and compare impacts."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from geo.archive import digest
from geo.world_mesh import decode
from tools.c04.corridor_sources import write_json
from tools.c04.funicolare import BASE, MID, PARENT, N, pinned, plan

runner = Path("build-zone/br_jolt_bike_runner").resolve()
reference = Path("output/motorcycle-dynamics-01")
controls = Path("output/c04-primary-20261212/ride-controls/full-route-04").resolve()


def impact(session, manifest, x, d):
    rear = plan(x, d)
    spawn = ",".join(map(str, [*rear, *(-N)]))
    cmd = [
        str(runner),
        str(session / manifest["start_part"] / "mesh.brmesh"),
        "600",
        "4.5",
        "--road-spawn=" + spawn,
        "--lean-assist",
        "--require-all-triangles",
        f"--facade-mesh={session}/castle-facades.brmesh",
    ]
    result = subprocess.run(cmd, capture_output=True, check=True)
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert all(r["facade_collision_loaded"] for r in records)
    pos = np.array([r["position"] for r in records])[:, [0, 2]]
    return float(np.min((pos - MID) @ N))


def ride(session, out):
    out.mkdir(exist_ok=False)
    old = json.loads((BASE / "manifest.json").read_bytes())
    m = json.loads((session / "manifest.json").read_bytes())
    pinned(BASE / "manifest.json", PARENT)
    assert old["spawn"] == m["spawn"] and old["review_starts"] == m["review_starts"]
    pinned(session / "route.geojson", digest(BASE / "route.geojson"))
    for a, b in zip(old["parts"], m["parts"], strict=True):
        assert a["id"] == b["id"]
        for field, name in [
            ("payload_sha256", "mesh.brmesh"),
            ("probe_sha256", "ground-probes.f32"),
        ]:
            pinned(session / b["id"] / name, a[field])
    before, after = [
        decode((path / "castle-facades.brmesh").read_bytes())
        for path in [BASE, session]
    ]
    assert (
        after.vertices[: len(before.vertices)] == before.vertices
        and after.triangles[: len(before.triangles)] == before.triangles
    )
    pinned(session / "castle-facades.brmesh", m["castle_facade_sha256"])
    start = m["start_part"]
    cmd = [
        str(runner),
        str(session / start / "mesh.brmesh"),
        "1300000",
        "0",
        "--road-spawn=" + ",".join(map(str, m["spawn"])),
        "--lean-assist",
        "--powered-cycle",
        "--require-all-triangles",
        f"--track-path={controls}/track.txt",
    ]
    cmd.extend(
        f"--corridor-part={session}/{p['id']}/mesh.brmesh"
        for p in m["parts"]
        if p["id"] != start
    )
    cmd.extend(
        [
            f"--facade-mesh={session}/castle-facades.brmesh",
            "--road-dynamics",
            f"--stops-path={controls}/stops.txt",
        ]
    )
    write_json(out / "command.json", cmd)
    with (
        (out / "ride.jsonl").open("xb") as data,
        (out / "native.log").open("xb") as log,
    ):
        subprocess.run(cmd, stdout=data, stderr=log, check=True)
    lines = (out / "native.log").read_text().splitlines()
    contacts = list(
        map(
            int,
            next(
                line for line in lines if line.startswith("CORRIDOR_CONTACT ")
            ).split()[1:],
        )
    )
    with (out / "ride.jsonl").open() as f:
        samples = [json.loads(line) for line in f]
    final = samples[-1]
    near = [
        {"tick": r["tick"], "position": r["position"], "rotation": r["rotation_xyzw"]}
        for r in samples
        if r.get("route", {}).get("along_m", 0) < 105 and r["tick"] < 20000
    ]
    write_json(out / "replay.json", near)
    data = {
        "manifest": digest(session / "manifest.json"),
        "runner": digest(runner),
        "ground_parts": len(m["parts"]),
        "old_faces": len(before.triangles),
        "added": len(after.triangles) - len(before.triangles),
        "contact": contacts,
        "same_trace": digest(out / "ride.jsonl")
        == digest(reference / "route-trajectory.jsonl"),
        "trace": digest(out / "ride.jsonl"),
        "stops": lines,
        "final": final["route"],
        "facade": final["facade_collision_loaded"],
        "impacts": {},
    }
    for name, x, d in [
        ("entrance", 1.1, 2.1),
        ("bench", 4.34, 6.6),
        ("planter", 7.9, 7.1),
        ("planter_edge", 10.75, 7.62),
        ("bollard", 4.38, 12.85),
        ("right_pier", 2.58, 4.65),
        ("left_pier", -5.64, 4.32),
        ("bin", -5.14, 5.75),
    ]:
        data["impacts"][name] = [impact(pkg, m, x, d) for pkg in (BASE, session)]
    write_json(out / "results.json", data)
    print(json.dumps(data, indent=2))
    assert data["same_trace"]
    for key in ["bollard", "right_pier", "left_pier", "bin", "planter_edge"]:
        previous, current = data["impacts"][key]
        assert current > previous + 0.5, key
    assert contacts[0] == contacts[1] == contacts[2] > 0 and contacts[3:] == [0, 0]
    assert (
        data["facade"]
        and final["route"]["stop"]
        and final["route"]["remaining_m"] <= 1.5
    )
    assert sum(line.startswith("RIDER_RESTART ") for line in lines) == 5


if __name__ == "__main__":
    ride(Path(sys.argv[1]).resolve(), Path(sys.argv[2]))
