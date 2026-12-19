# SPDX-License-Identifier: GPL-3.0-only
"""Supplement to tools.damage01.compare. Run on a fresh matched set of viewer traces."""

import json
import sys
from pathlib import Path

import numpy as np

root = Path(sys.argv[1])
profiles = ["physics03", "elastic", "damage", "refine-damage", "quarter-damage"]
wall = ["tap", "touch", "bump", "light", "medium", "hard", "glance", "recover"]
route = ["up", "down", "return"]
cases = ["park", "slow", "turn", "pulse", "stop"] + wall + route
duration = [5, 2, 2, 1.5, 4, 6, 5, 5, 4, 3, 2, 3.2, 3.2, 12, 12, 10]
checks = {}
runs = {}
events = {}
samples = {}
report = {"runs": runs, "comparisons": {}, "checks": checks}


def gate(key, value):
    checks[key] = bool(value)
    if not value:
        print("FAILED", key, file=sys.stderr)


def path(a):
    return float(np.hypot(np.diff(a["x"]), np.diff(a["z"])).sum())


def stats(a):
    return [float(np.mean(a)), float(np.percentile(a, 95)), float(np.max(a))]


def driven(a):
    return (
        (a["throttle"] > 0)
        & (a["firing"] > 0)
        & (a["lever"] > 0)
        & (a["ratio"] > 0)
        & (a["clutch_nm"] > 0)
    )


def both(a):
    return a["front"] * a["rear"]


def first(links, key):
    return min((x[key] for x in links if x[key] >= 0), default=None)


def dissipation(e):
    # Signed net loss to rigid and tyre contacts, plus dashpots and irreversible
    # material. Do not add wall work again or count recoverable spring motion.
    return (
        e["plastic"]
        + e["fracture"]
        + e["loss"]
        + e["wall_loss"]
        + e["damper"]
        - e["rigid"]
        - e["road"]
        - e["brake"]
        - e["rolling"]
        - e["clutch"]
        - e["drive"]
    )


for profile in profiles:
    base = root / profile
    proc = json.loads((base / "process.json").read_text())
    if (
        proc["profile"] != profile
        or proc["mode"] != "test"
        or proc["exit_code"]
        or proc["manifest"]
        != "bee06c396a97edc7472706434f264ddb85c7e1976f429c822853a2420374290d"
    ):
        raise ValueError(proc)
    rows = runs[profile] = {"process": proc}
    for case, seconds in zip(cases, duration):
        label = f"{profile}/{case}"
        a = np.genfromtxt(base / (case + ".csv"), names=True, delimiter=",")
        if not np.all(np.isfinite(a.view("f8"))) or not np.array_equal(
            a["tick"], np.arange(1, round(240 * seconds) + 1)
        ):
            raise ValueError(label)
        samples[profile, case] = a
        for k in ["steer", "brake", "throttle", "gear_cmd", "lever", "starter"]:
            if not np.array_equal(a[k], samples["physics03", case][k]):
                raise ValueError(label + " input " + k)
        row = rows[case] = {
            "peak_mps": a["speed"].max(),
            "end_mps": a["speed"][-1],
            "distance": path(a),
            "rise": a["y"][-1] - a["y"][0],
            "bank": abs(a["lean"]).max(),
            "support": both(a).mean(),
            "native_us": stats(a["us"]),
            "peak_steps": int(max(a["substeps"])),
            "gap_mm": a["gap"][-1] * 1000,
            "cuts": int(a["cuts"][-1]),
            "islands": int(a["islands"][-1]),
        }
        if profile != "physics03":
            event = events[profile, case] = json.loads(
                (base / (case + ".json")).read_text()
            )
            e = event["audit"]
            links = event["paths"]
            broken = [i for i, x in enumerate(links) if x["break"] >= 0]
            if (
                len(links) != 20
                or len(broken) != row["cuts"]
                or len(set(event["partition"])) != row["islands"]
            ):
                raise ValueError(label + " topology")
            threshold = max(
                10, 0.05 * (e["initial"] + abs(e["gravity"]) + e["positive"])
            )
            row.update(
                registration_m=event["registration_m"],
                residual=e["residual"],
                peak_error=e["peak"],
                allowance=threshold,
                peak_force=max(a["audit_peak_load"]),
                peak_yield=max(a["audit_peak_yield"]),
                plastic_mm=1000 * a["set"][-1],
                first_yield=first(links, "yield"),
                first_cut=first(links, "break"),
                broken=broken,
                partition=event["partition"],
                material=e["plastic"] + e["fracture"],
                loss=dissipation(e),
                projection=e["projection"],
                jump=[e["linear_jump"], e["angular_jump"]],
            )
            gate(label + "/energy", abs(e["residual"]) <= threshold)
            gate(label + "/release", max(row["jump"]) <= 1e-4)
        if case in route:
            row.update(
                driven_s=driven(a).sum() / 240,
                surfaces={
                    k: np.bincount(a[k].astype(int), minlength=4).tolist()
                    for k in ("front_ground", "rear_ground")
                },
                grip_deg=np.degrees(a["grip_bias"][-1200:].mean()),
                axle_height_difference_range_m=np.ptp(a["front_y"] - a["rear_y"]),
                front_range=np.ptp(a["f_travel"]),
                rear_range=np.ptp(a["r_travel"]),
            )
        if case in ["up", "down"]:
            row.update(
                front_load=[
                    np.mean(a["front_n"][2280:2440]),
                    np.mean(a["front_n"][2500:2700]),
                ],
                rear_load=[
                    np.mean(a["rear_n"][2280:2440]),
                    np.mean(a["rear_n"][2500:2700]),
                ],
            )
        if case in ["up", "down"]:
            ref = runs["physics03"][case]
            moving = a["speed"] > 2
            turn = a["steer"] != 0
            gate(
                label + "/powered",
                row["distance"] >= 60
                and row["driven_s"] >= 6
                and row["peak_mps"] >= 10
                and a["speed"][0] < 0.1
                and row["rise"] * (1 if case == "up" else -1) > 0
                and row["support"] >= 0.95
                and row["bank"] < 42
                and abs(row["bank"] - ref["bank"]) <= 6
                and abs(row["end_mps"] - ref["end_mps"]) <= 1
                and not a["cuts"].any()
                and not a["set"].any()
                and (turn & (a["speed"] >= 10)).any()
                and (turn & moving & (a["speed"] < 10)).any()
                and (
                    (np.diff(a["gear_cmd"]) == 1)
                    & (a["gear_cmd"][1:] == 2)
                    & (a["lever"][1:] == 0)
                ).any()
                and (moving & (a["brake"] > 0)).any(),
            )
        if case == "return" and profile in profiles[2:]:
            b = a[-1200:]
            control = samples["elastic", case][-1200:]
            row["final5"] = window = {
                "both_driven": (both(b) * driven(b)).mean(),
                "distance": path(b),
                "steering_delta_deg": np.degrees(
                    np.mean(b["steering"] - control["steering"])
                ),
                "bank_delta_deg": np.mean(b["lean"] - control["lean"]),
                "end_offset_m": np.hypot(
                    b["x"][-1] - control["x"][-1], b["z"][-1] - control["z"][-1]
                ),
            }
            gate(
                label + "/damaged",
                window["both_driven"] >= 0.95
                and window["distance"] >= 20
                and not a["cuts"].any()
                and b["set"][0] > 0
                and max(x["bend"] + x["set"] for x in links) > 0
                and abs(window["steering_delta_deg"]) > 0.01,
            )

# Separate follow-up probe. At 0.5 s all beams are already gone.
# Compare every recorded physical field with a zero-input reference.
probe = np.genfromtxt(root / "damage/disconnect.csv", names=True, delimiter=",")
quiet = samples["damage", "hard"]
command = {"steer", "brake", "us", "throttle", "gear_cmd", "lever", "starter", "ratio"}
gate(
    "damage/disconnect/control",
    probe.dtype.names == quiet.dtype.names
    and len(probe) == len(quiet)
    and (probe["cuts"][119:] == 20).all()
    and all(np.any(probe[k][120:] != 0) for k in command - {"us"})
    and all(
        np.array_equal(probe[k], quiet[k])
        for k in probe.dtype.names
        if k not in command
    )
    and json.loads((root / "damage/disconnect.json").read_text())
    == events["damage", "hard"],
)

for case in wall:
    ref = profiles[-1]
    q = runs[ref][case]
    for p in profiles[2:4]:
        label = f"{p}/{case}"
        current = runs[p][case]
        travel = lambda name, case=case: np.array(
            [x["travel"] * 1000 for x in events[name, case]["paths"]]
        )
        delta = abs(travel(p) - travel(ref)).max()

        def timing(k, current=current, q=q):
            a, b = current[k], q[k]
            if a is None or b is None:
                return a == b
            return abs(a - b) <= 1 / 240

        result = report["comparisons"][label] = {
            "travel_error_mm": delta,
            "break_delta_ms": [
                1000 * (x["break"] - y["break"])
                if x["break"] >= 0 and y["break"] >= 0
                else None
                for x, y in zip(events[p, case]["paths"], events[ref, case]["paths"])
            ],
            "travel_delta_mm": (travel(p) - travel(ref)).tolist(),
            "timing": timing("first_cut") and timing("first_yield"),
            "paths": current["broken"] == q["broken"]
            and current["partition"] == q["partition"],
            "material_delta": current["material"] - q["material"],
            "loss_delta": current["loss"] - q["loss"],
        }
        gate(
            label + "/converged",
            result["timing"]
            and result["paths"]
            and delta <= max(1, 0.1 * q["plastic_mm"])
            and abs(result["material_delta"]) <= max(10, 0.1 * q["material"])
            and abs(result["loss_delta"]) <= max(10, 0.1 * q["loss"]),
        )
print(json.dumps(report, indent=2, allow_nan=False))
sys.exit(int(not all(checks.values())))
