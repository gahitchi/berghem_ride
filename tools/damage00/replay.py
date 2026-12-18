# SPDX-License-Identifier: GPL-3.0-only
"""Package the measured 240 Hz assembly samples in an offline inspector."""
import csv
import json
from pathlib import Path
import sys

out = Path(sys.argv[1])
samples = {}
with (out/"nodes.csv").open() as f:
    for r in csv.DictReader(f):
        run = samples.setdefault(r["test"] + r["method"], [])
        if int(r["tick"]) != len(run):
            raise ValueError("missing frame")
        if not run:
            links = list(map(int, r["links"].split()))
        run.append([list(map(float, r["xyz_m"].split())),
                    list(map(int, r["plastic"].split())),
                    list(map(int, r["broken"].split()))])

with (out/"history.csv").open() as f:
    for r in csv.DictReader(f):
        key = r["test"] + r["method"]
        if key in samples and r["sub"] == "16" and r["iterations"] == (
                "4" if r["method"] in ("xpbd", "jolt") else "1"):
            frame = samples[key][round(float(r["t_s"])*240)]
            if len(frame[2]) != int(r["cuts"]):
                raise ValueError("cut history mismatch")
            frame.extend([float(r["E_J"]), float(r["plastic_J"])])

with (out/"trials.csv").open() as f:
    for r in csv.DictReader(f):
        key = r["test"] + r["method"]
        if key in samples and r["sub"] == "16" and r["iterations"] == (
                "4" if r["method"] in ("xpbd", "jolt") else "1"):
            run = samples[key]
            run[0].extend([float(r["E0_J"]), 0])
            if len(run) != 97 or any(len(frame) != 5 for frame in run):
                raise ValueError("incomplete replay")

template = Path(__file__).with_name("replay.html").read_text()
data = json.dumps([links, samples], allow_nan=False, separators=(",", ":"))
(out/"review.html").write_text(template.replace("/*DATA*/", data))

