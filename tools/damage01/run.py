# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import argparse, subprocess, os, time, resource, json, shutil
from tools.c04.ride_session import corridor_command, load_preview_manifest

p = argparse.ArgumentParser()
p.add_argument("mode", choices=["ride", "smoke", "test", "render", "replay"])
p.add_argument(
    "profile",
    choices=[
        "physics03",
        "elastic",
        "damage",
        "refine-elastic",
        "refine-damage",
        "quarter-damage",
    ],
)
p.add_argument(
    "--package", type=Path, default=Path("../repo/output/cycle08/owner-review")
)
p.add_argument("--start", default="mura-east")
p.add_argument(
    "--godot", type=Path, default=Path("../toolchain/Godot_v4.4.1-stable_linux.x86_64")
)
p.add_argument("--out", type=Path)
p.add_argument("--recording", type=Path)
p.add_argument("--headless", action="store_true")
p.add_argument("--verbose", action="store_true")
a = p.parse_args()
root = a.package.resolve()
m, digest = load_preview_manifest(root)
args = (
    ["--headless"]
    if a.mode in ("test", "smoke")
    else ["--resolution", "1920x1080", "--disable-vsync"]
)
if a.headless:
    args = ["--headless"]
if a.verbose:
    args.append("--verbose")
if a.mode == "ride":
    entry = ["res://jolt_bike_viewer.tscn"]
elif a.mode == "smoke":
    entry = ["--script", "res://qualify_colle_aperto.gd"]
else:
    entry = ["--script", "res://qualify_damage01.gd"]
    if a.mode == "replay":
        if not a.recording or a.profile == "physics03":
            p.error("use damage and --recording")
        os.environ["DAMAGE_REPLAY"] = str(a.recording.resolve())
    elif not a.out:
        p.error("supply --out")
if a.out:
    a.out.mkdir(parents=True, exist_ok=False)
    os.environ["DAMAGE_OUTPUT"] = str(a.out.resolve())
cmd = corridor_command(a.godot, root, m, digest, a.start, args, entry, physics03=True)
if a.profile != "physics03":
    cmd += ["--" + a.profile + "-01"]
monitor = None
if a.mode == "render" and shutil.which("nvidia-smi"):
    monitor = subprocess.Popen(
        [
            "nvidia-smi",
            "--query-gpu=timestamp,name,utilization.gpu,memory.used",
            "--format=csv",
            "-lms",
            "200",
            "-f",
            str(a.out / "gpu.csv"),
        ]
    )
t = time.monotonic()
try:
    result = subprocess.call(cmd)
    wall = time.monotonic() - t
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    if a.out:
        stats = dict(
            profile=a.profile,
            mode=a.mode,
            manifest=digest,
            elapsed_s=wall,
            cpu_pct_one_core=100 * (usage.ru_utime + usage.ru_stime) / wall,
            peak_rss_mib=usage.ru_maxrss / 1024,
            exit_code=result,
        )
        (a.out / "process.json").write_text(json.dumps(stats, indent=2) + "\n")
finally:
    if monitor:
        monitor.terminate()
        monitor.wait()
raise SystemExit(result)
