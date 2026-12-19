# SPDX-License-Identifier: GPL-3.0-only
"""Summarize warm gameplay batches. Synchronous captures use another process."""

import csv
import json
import sys
from pathlib import Path

import numpy as np

root = Path(sys.argv[1])
proc = json.loads((root / "process.json").read_text())
if proc["mode"] != "render" or proc["profile"] != "damage" or proc["exit_code"]:
    raise ValueError(proc)


def stats(x):
    return {
        "mean": float(np.mean(x)),
        "p95": float(np.percentile(x, 95)),
        "max": float(np.max(x)),
    }


result = {"process": proc, "cases": {}}
passed = True
for label, seconds in dict(
    up=12, down=12, light=4, medium=3, hard=2, **{"return": 10}
).items():
    a = np.genfromtxt(root / (label + "-frames.csv"), delimiter=",", names=True)
    if (
        not np.array_equal(a["tick"], np.arange(4, 240 * seconds + 1, 4))
        or not np.isfinite(a.view("f8")).all()
    ):
        raise ValueError(label)
    row = result["cases"][label] = {
        k: stats(a[k])
        for k in [
            "wall_ms",
            "native_ms",
            "render_cpu_ms",
            "render_gpu_ms",
            "vram_bytes",
        ]
    }
    for key in ["cuts", "plastic"]:
        active = np.diff(a[key], prepend=0) > 0
        if active.any():
            row[key + "_frames"] = int(active.sum())
            row[key + "_wall_ms"] = stats(a["wall_ms"][active])
            row[key + "_native_ms"] = stats(a["native_ms"][active])
        elif label in ["medium", "hard"] or (key == "plastic" and label == "return"):
            raise ValueError(label + " missing " + key)
    passed &= row["wall_ms"]["p95"] <= 16.67
result["wall_budget"] = passed
gpu = []
if (root / "gpu.csv").exists():
    with (root / "gpu.csv").open() as stream:
        for record in csv.reader(stream):
            if len(record) == 4 and "RTX 4050" in record[1]:
                gpu.append([float(x.split()[0]) for x in record[2:]])
if gpu:
    activity, memory = np.array(gpu).T
    result.update(
        device_samples=len(gpu),
        device_util_pct=stats(activity),
        device_mib=stats(memory),
    )
else:
    result["device_samples"] = 0
print(json.dumps(result, indent=2, allow_nan=False))
sys.exit(2 if not gpu else int(not passed))
