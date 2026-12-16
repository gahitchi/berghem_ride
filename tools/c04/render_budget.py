# SPDX-License-Identifier: GPL-3.0-only
"""Measure repeatable render workloads at representative C04 review stops."""

import argparse
import csv
import json
import os
from pathlib import Path
import subprocess

from tools.c04.ride_session import corridor_command, load_preview_manifest


VIEWS = {
    "funicolare": (None, "forward", True),
    "mura-east": ("mura-east", "sweep", True),
    "cento-piane-road": ("cento-piane", "forward", True),
    "cento-piane-panorama": ("cento-piane", "panorama", True),
    "cento-piane-panorama-control": ("cento-piane", "panorama", False),
    "san-giacomo": ("san-giacomo", "sweep", True),
    "santa-grata": ("santa-grata", "sweep", True),
    "san-giovanni": ("san-giovanni", "sweep", True),
    "cavagnis-hairpin": ("cavagnis-hairpin", "sweep", True),
    "san-vigilio-upper": ("san-vigilio-upper", "sweep", True),
    "castle-approach": ("castle-approach", "sweep", True),
    "castle-forecourt": ("castle-forecourt", "sweep", True),
    "castle-belvedere": ("castle-forecourt", "castle", True),
}
RESULT = "C04_RENDER_MEASURE "
FRAME_P95_MS = 16.7
DEVICE_PEAK_MIB = 5 * 1024
NVIDIA_FIELDS = (
    "timestamp", "pci.bus_id", "name", "driver_version", "memory.total", "memory.used",
    "utilization.gpu", "temperature.gpu", "clocks.sm", "power.draw",
)


def measure_view(args, root, manifest, digest, name):
    start, view, backdrop_visible = VIEWS[name]
    if args.smoke:
        engine = ["--headless", "--max-fps", "60"]
    else:
        engine = ["--rendering-method", "forward_plus", "--rendering-driver", "vulkan",
                  "--resolution", "1920x1080", "--disable-vsync", "--max-fps", "0"]
        if args.fullscreen:
            engine.append("--fullscreen")
        if args.gpu_index is not None:
            engine.extend(["--gpu-index", str(args.gpu_index)])
    command = corridor_command(args.godot, root, manifest, digest, start, engine,
                               ["--script", "res://qualify_c04_render.gd"])
    config = {"smoke": args.smoke, "view": view, "backdrop_visible": backdrop_visible,
              "warmup_s": 0.1 if args.smoke else 6.0,
              "sample_s": 0.3 if args.smoke else 12.0}
    env = dict(os.environ, BERGAMORIDE_RENDER_MEASURE=json.dumps(config))
    log = args.output / f"{name}.log"
    print(f"Measuring {name}", flush=True)
    with log.open("w") as stream:
        job = subprocess.run(command, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=180)
    findings = [json.loads(line[len(RESULT):]) for line in log.read_text().splitlines() if line.startswith(RESULT)]
    if job.returncode != 0 or len(findings) != 1:
        raise RuntimeError(f"{name} benchmark did not complete. See {log}")
    result = findings[0]
    if not args.smoke:
        if result["vsync_mode"] != 0 or result["scaling_3d"] != 1.0 or result["driver"] != "vulkan":
            raise RuntimeError(f"{name} used unexpected rendering settings. See {log}")
        print(f"  Frame p95 {result['frames']['p95_ms']:.2f} ms, "
              f"GPU p95 {result['viewport_gpu']['p95_ms']:.2f} ms", flush=True)
    return result


def nvidia_summary(path):
    samples = {}
    with path.open() as stream:
        for row in csv.reader(stream, skipinitialspace=True):
            if len(row) != len(NVIDIA_FIELDS) or "RTX 4050" not in row[2]:
                continue
            sample = dict(zip(NVIDIA_FIELDS, row))
            try:
                used_mib = int(sample["memory.used"])
                total_mib = int(sample["memory.total"])
            except ValueError:
                continue
            gpu = samples.setdefault(sample["pci.bus_id"], {
                "adapter": sample["name"], "driver": sample["driver_version"],
                "total_mib": total_mib, "samples": 0, "peak_used_mib": 0,
                "first_used_mib": used_mib,
            })
            gpu["samples"] += 1
            gpu["peak_used_mib"] = max(gpu["peak_used_mib"], used_mib)
    return samples


def measure(args):
    root = args.session.resolve()
    manifest, digest = load_preview_manifest(root)
    args.output.mkdir(parents=True, exist_ok=False)
    args.output = args.output.resolve()
    nvidia_log = args.output / "nvidia-smi.csv"
    starts = manifest.get("review_starts", {})
    views = args.view or [name for name, (start, _, _) in VIEWS.items() if start is None or start in starts]
    results = {}
    gpu_sampler = None
    with nvidia_log.open("w") as stream:
        if not args.smoke:
            try:
                gpu_sampler = subprocess.Popen([
                    "nvidia-smi", "--query-gpu=" + ",".join(NVIDIA_FIELDS),
                    "--format=csv,noheader,nounits", "--loop-ms=250",
                ], stdout=stream, stderr=subprocess.STDOUT)
            except FileNotFoundError:
                stream.write("nvidia-smi is unavailable\n")
        try:
            for name in views:
                results[name] = measure_view(args, root, manifest, digest, name)
        finally:
            if gpu_sampler is not None and gpu_sampler.poll() is None:
                gpu_sampler.terminate()
                gpu_sampler.wait(timeout=5)
    devices = nvidia_summary(nvidia_log) if not args.smoke else {}
    peak_device_mib = next(iter(devices.values()))["peak_used_mib"] if len(devices) == 1 else None
    observed_p95 = [row["frames"]["p95_ms"] for row in results.values() if row["backdrop_visible"]]
    frame_target = None
    if not args.smoke and observed_p95:
        frame_target = max(observed_p95) <= FRAME_P95_MS
    report = {
        "schema": 1, "package": root.name, "manifest_sha256": digest,
        "scope": "parked rider camera views", "headless_smoke": args.smoke, "views": results,
        "target": {"frame_p95_ms": FRAME_P95_MS, "whole_device_peak_mib": DEVICE_PEAK_MIB},
        "frame_target_met_for_sampled_views": frame_target,
        "whole_device_memory_target_met": None if peak_device_mib is None else peak_device_mib <= DEVICE_PEAK_MIB,
        "nvidia_devices": devices,
    }
    receipt = args.output / "render-budget.json"
    receipt.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    parser.add_argument("--godot", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--view", action="append", choices=VIEWS, help="repeat to select individual views")
    parser.add_argument("--gpu-index", type=int, help="Godot's Vulkan device index if automatic selection fails")
    parser.add_argument("--fullscreen", action="store_true", help="use a fullscreen 1920 × 1080 desktop")
    parser.add_argument("--smoke", action="store_true", help="verify the harness headlessly without GPU measurements")
    args = parser.parse_args()
    try:
        measure(args)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
