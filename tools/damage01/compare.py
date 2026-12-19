# SPDX-License-Identifier: GPL-3.0-only
"""Read the actual 240 Hz C04 scene traces and apply gates.md."""

from pathlib import Path
import sys
import json
import numpy as np

base = Path(sys.argv[1])
normal = ["park", "slow", "turn", "pulse", "stop"]
hits = ["tap", "touch", "bump", "light", "medium", "hard", "glance", "recover"]
report = {}
gates = {}
reference = {}
for profile in ("physics03", "elastic", "damage", "refine-damage"):
    folder = base / profile
    process = json.loads((folder / "process.json").read_text())
    if (
        process["exit_code"]
        or process["profile"] != profile
        or process["mode"] != "test"
    ):
        raise ValueError(f"wrong or incomplete run {profile}")
    if report and process["manifest"] != report["physics03"]["process"]["manifest"]:
        raise ValueError("different roads")
    report[profile] = {"process": process}
    for case in normal + hits:
        r = np.genfromtxt(folder / (case + ".csv"), names=True, delimiter=",")
        if not np.all(np.isfinite(r.view("f8"))) or not np.array_equal(
            r["tick"], np.arange(1, len(r) + 1)
        ):
            raise ValueError(f"bad trace {profile} {case}")
        if profile == "physics03":
            reference[case] = r
        for key in ("steer", "brake", "tick"):
            if not np.array_equal(reference[case][key], r[key]):
                raise ValueError("different inputs")

        def first(key):
            rows = np.flatnonzero(r[key] > 0.0)
            return int(rows[0]) + 1 if len(rows) else None

        def end(key):
            return float(r[key][-1])

        distance = np.hypot(np.diff(r["x"]), np.diff(r["z"]))
        supported = r["front"] * r["rear"]
        first_set = first("set")
        row = dict(
            ticks=len(r),
            end_mps=end("speed"),
            bank_deg=abs(r["lean"]).max(),
            both=supported.mean(),
            min_steps=int(r["substeps"].min()),
            max_steps=int(r["substeps"].max()),
            mean_us=r["us"].mean(),
            p95_us=np.percentile(r["us"], 95),
            max_us=int(r["us"].max()),
            gap_peak_mm=1000 * r["gap"].max(),
            gap_end_mm=1000 * end("gap"),
            first_set=first_set,
            travel_mm=1000 * end("set"),
            first_break=first("cuts"),
            cuts=int(end("cuts")),
            islands=int(end("islands")),
            release_error=end("release_error"),
            wheelbase_end_m=end("wheelbase"),
            rise_m=end("y") - r["y"][0],
        )
        if first_set:
            row["supported_after_yield_m"] = float(
                (distance * supported[1:])[first_set - 1 :].sum()
            )
        if case == "stop":
            stop = np.flatnonzero((r["tick"] > 60) & (r["speed"] < 0.3))
            if not len(stop):
                raise ValueError("no stop")
            row["stop_m"] = distance[59 : stop[0]].sum()
        if case in normal:
            ref = report["physics03"].get(case, row)
            ok = (
                row["both"] >= 0.95
                and row["bank_deg"] < 42
                and abs(row["bank_deg"] - ref["bank_deg"]) <= 6
                and abs(row["end_mps"] - ref["end_mps"]) <= 1
                and not first_set
                and row["islands"] == 1
            )
            if case == "park":
                ok = ok and end("speed") < 0.1 and abs(end("lean")) < 3
            if case == "stop":
                ok = (
                    ok
                    and end("speed") < 0.3
                    and abs(row["stop_m"] / ref["stop_m"] - 1) <= 0.15
                )
            gates[profile + "/" + case] = bool(ok)
        report[profile][case] = {
            k: round(float(v), 9) if isinstance(v, (float, np.floating)) else v
            for k, v in row.items()
        }
    if profile in ("damage", "refine-damage"):
        rows = report[profile]
        for name in ("touch", "bump", "light"):
            row = rows[name]
            gates[profile + "/" + name + "_elastic"] = (
                row["first_set"] is None
                and row["gap_peak_mm"] > 4
                and row["gap_end_mm"] < 2
            )
        for name in ("glance", "recover"):
            row = rows[name]
            gates[profile + "/" + name + "_ride"] = (
                row["islands"] == 1 and row.get("supported_after_yield_m", 0) >= 3
            )
        gates[profile + "/separate"] = (
            rows["hard"]["islands"] > 1 and 0 < rows["hard"]["release_error"] < 0.0001
        )
report["checks"] = gates
print(json.dumps(report, indent=2, allow_nan=False))
for key, ok in gates.items():
    if not ok:
        print("FAILED", key, file=sys.stderr)
sys.exit(0 if all(gates.values()) else 1)
