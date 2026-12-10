#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Run the pinned Godot presentation checks; never accept script errors."""
import datetime
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
GODOT = ROOT.parent / "toolchain/Godot_v4.4.1-stable_linux.x86_64"
MARKERS = ("SCRIPT ERROR:", "ERROR:")
SCRIPTS = ("zontes_lcd.gd", "bike_visual.gd", "jolt_bike_viewer.gd",
           "qualify_zontes_warnings.gd", "qualify_zontes_brake_preview.gd",
           "qualify_zontes_brake_assets.gd", "qualify_zontes_tyre_mesh.gd", "qualify_zontes_rim_mesh.gd")

def main():
    if len(sys.argv) != 2:
        print("Usage: qualify_zontes_presentation.py output/<existing-brake-set>")
        return 2
    folder = Path(sys.argv[1]).resolve()
    if not folder.is_relative_to((ROOT / "output").resolve()) or not folder.is_dir():
        print("Existing output/ asset directory required")
        return 2
    if not GODOT.is_file():
        print("Pinned Godot not installed:", GODOT)
        return 2
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    receipt = folder / f"presentation-{stamp}.json"
    results = []
    def run(label, args, expected=None):
        argv = [str(GODOT), "--headless", "--path", str(ROOT / "game"), *args]
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=60)
            output = p.stdout + "\n" + p.stderr
            errors = [line for line in output.splitlines() if any(m in line for m in MARKERS)]
            # Require the exact test completion line, not merely a zero exit.
            passed = p.returncode == 0 and not errors and (expected is None or expected in output.splitlines())
            results.append(dict(label=label, exit_code=p.returncode, errors=errors,
                                passed=passed, output=output))
            print(output, end="")
            print(label, "PASS" if passed else "FAIL")
            return passed
        except (OSError, subprocess.TimeoutExpired) as exc:
            results.append(dict(label=label, passed=False, error=str(exc)))
            print(label, "FAIL", exc)
            return False
    passed = True
    for script in SCRIPTS:
        passed = run("parse:"+script, ["--check-only", "--script", "res://"+script]) and passed
    if passed:
        warnings = run("warnings", ["--script", "res://qualify_zontes_warnings.gd"], "Zontes warning logic PASS")
        preview = run("preview", ["--script", "res://qualify_zontes_brake_preview.gd", "--", str(folder)], "GODOT_BRAKE_PREVIEW pass")
        tyres = run("tyres", ["--script", "res://qualify_zontes_tyre_mesh.gd"], "GODOT_TYRE_MESH pass")
        rims = run("rims", ["--script", "res://qualify_zontes_rim_mesh.gd"], "GODOT_RIM_MESH pass")
        passed = warnings and preview and tyres and rims
    with receipt.open("x", encoding="utf-8") as f:
        json.dump(dict(status="pass" if passed else "fail", production_admitted=False,
                       checks=results), f, indent=2)
        f.write("\n")
    print("PRESENTATION_GATE", "pass" if passed else "fail", receipt)
    return 0 if passed else 1

if __name__ == "__main__":
    sys.exit(main())
