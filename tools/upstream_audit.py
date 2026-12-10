#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pinned upstream acquisition and isolated TUM steering reference.
No upstream code execution or production parameter admission.
"""
import argparse
import bisect
import hashlib
import json
import math
from pathlib import Path
import tempfile
import urllib.request

MANIFEST = Path(__file__).resolve().parents[1] / "upstream" / "reference-lock.json"
MAX_BYTES = 2 * 1024 * 1024


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def verify_bytes(data, entry):
    if len(data) != entry["bytes"] or git_blob(data) != entry["git_blob_sha1"]:
        raise ValueError(f"source mismatch: {entry['path']}")
    return data


def source_path(root, source, entry):
    return root / source["id"] / source["commit"] / entry["path"]


def read_checked(root, source, entry):
    path = source_path(root, source, entry)
    if path.stat().st_size != entry["bytes"]:
        raise ValueError(f"source size mismatch: {path}")
    return verify_bytes(path.read_bytes(), entry)


def acquire(root, source):
    for entry in source["files"]:
        path = source_path(root, source, entry)
        if path.exists():
            read_checked(root, source, entry)
            continue
        if not 0 < entry["bytes"] <= MAX_BYTES:
            raise ValueError("source size outside budget")
        url = f"https://raw.githubusercontent.com/{source['repository']}/{source['commit']}/{entry['path']}"
        request = urllib.request.Request(url, headers={"User-Agent": "BergamoRide-reference-audit/1"})
        with urllib.request.urlopen(request, timeout=30) as reply:
            data = reply.read(entry["bytes"] + 1)
        verify_bytes(data, entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            temporary = Path(out.name)
            try:
                out.write(data)
                out.close()
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)


def numeric_rows(data):
    rows = [[float(v) for v in line.split()] for line in data.decode("ascii").splitlines() if line.strip()]
    if not rows or any(not math.isfinite(v) for row in rows for v in row):
        raise ValueError("empty or nonfinite table")
    return rows


def axis_values(data):
    rows = numeric_rows(data)
    if any(len(row) != 1 for row in rows):
        raise ValueError("axis must contain one column")
    values = [row[0] for row in rows]
    if len(values) < 2 or any(a >= b for a,b in zip(values, values[1:])):
        raise ValueError("axis must be strictly increasing")
    return values


def bracket(axis, x):
    if not math.isfinite(x) or not axis[0] <= x <= axis[-1]:
        raise ValueError("outside upstream table domain; extrapolation forbidden")
    i = min(bisect.bisect_right(axis, x) - 1, len(axis) - 2)
    return i, (x-axis[i])/(axis[i+1]-axis[i])


def interpolate(xs, ys, rows, x, y):
    if len(rows) != len(ys) or any(len(row) != len(xs) for row in rows):
        raise ValueError("table shape mismatch")
    i,u = bracket(xs,x)
    j,v = bracket(ys,y)
    a = rows[j][i]*(1-u) + rows[j][i+1]*u
    b = rows[j+1][i]*(1-u) + rows[j+1][i+1]*u
    return a*(1-v)+b*v


def tum_steering(root, source, speed, roll, target):
    entries = {entry["path"]:entry for entry in source["files"]}
    def data(name):
        return read_checked(root, source, entries[name])
    xs = axis_values(data("Data/vel.txt"))
    ys = axis_values(data("Data/roll_des.txt"))
    if not math.isfinite(target) or not ys[0] <= target <= ys[-1]:
        raise ValueError("target outside reference roll domain")
    gains = numeric_rows(data("Data/P_par.txt"))
    moments = numeric_rows(data("Data/steer_mom_stat.txt"))
    gain = interpolate(xs,ys,gains,speed,roll)
    feedforward = interpolate(xs,ys,moments,speed,roll)
    torque = gain*(target-roll)+feedforward
    if not math.isfinite(torque):
        raise ValueError("nonfinite reference result")
    return {"scope":"reference_only", "source_commit":source["commit"],
            "interpolation":"bilinear_candidate_not_mbsim_parity_verified",
            "speed_m_s":speed,"upstream_roll_rad":roll,"upstream_target_rad":target,
            "gain":gain,"feedforward_nm":feedforward,"upstream_torque_nm":torque,
            "zontes_admitted":False,"runtime_admitted":False}


def self_test():
    assert git_blob(b"") == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
    xs,ys = [0.,2.],[0.,4.]
    rows = [[0.,2.],[4.,6.]]
    assert interpolate(xs,ys,rows,1.,2.) == 3.
    assert interpolate(xs,ys,rows,2.,4.) == 6.
    try:
        interpolate(xs,ys,rows,-1.,2.)
    except ValueError:
        pass
    else:
        raise AssertionError("extrapolation accepted")
    try:
        verify_bytes(b"x",{"path":"fixture","bytes":1,"git_blob_sha1":"0"*40})
    except ValueError:
        pass
    else:
        raise AssertionError("corruption accepted")
    print(json.dumps({"self_test":"pass","scope":"synthetic_only"}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,help="external source cache (required except self-test)")
    sub = parser.add_subparsers(dest="action",required=True)
    for action in ("acquire","verify"):
        command = sub.add_parser(action)
        command.add_argument("source",choices=("all","jolt","tum","chrono"))
    command = sub.add_parser("tum-steering")
    command.add_argument("speed",type=float)
    command.add_argument("roll",type=float)
    command.add_argument("target",type=float)
    sub.add_parser("self-test")
    args = parser.parse_args()
    if args.action == "self-test":
        self_test()
        return
    if args.cache is None:
        parser.error("--cache required")
    sources = json.loads(MANIFEST.read_text(encoding="utf-8"))["sources"]
    if args.action == "tum-steering":
        source = next(s for s in sources if s["id"] == "tum")
        print(json.dumps(tum_steering(args.cache,source,args.speed,args.roll,args.target),allow_nan=False))
        return
    for source in sources:
        if args.source not in ("all",source["id"]):
            continue
        if args.action == "acquire":
            acquire(args.cache,source)
        receipt=[]
        for entry in source["files"]:
            data = read_checked(args.cache,source,entry)
            receipt.append({"path":entry["path"],"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),"git_blob_sha1":entry["git_blob_sha1"]})
        print(json.dumps({"source":source["id"],"commit":source["commit"],"files":receipt,"verified_bytes":True,"runtime_admitted":False}))


if __name__ == "__main__":
    main()
