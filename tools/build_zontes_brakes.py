#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Generate visual candidates in a fresh output directory, qualify via Blender.
No game resource is modified. Failure is preserved in the output receipts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "assets/zontes-zt125-u-2024/brakes.json"
QUALIFIER = ROOT / "tools/qualify_zontes_brakes_blender.py"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run(argv, log, *, source=None, env=None):
    with log.open("w", encoding="utf-8") as out:
        p = subprocess.run(argv, input=source, text=True, stdout=out,
                           stderr=subprocess.STDOUT, env=env, timeout=180)
    if p.returncode:
        raise RuntimeError(f"command failed ({p.returncode}): see {log}")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--blender", default="/usr/bin/blender")
    a = parser.parse_args()
    out = a.out.resolve()
    # Restrict generated files to a new directory within the ignored output tree.
    base = ROOT / "output"
    if not out.is_relative_to(base.resolve()) or out == base.resolve():
        parser.error("--out must be a new directory below repository output/")
    out.mkdir(parents=True, exist_ok=False)
    report = {"status": "failed", "production_admitted": False,
              "profile_sha256": sha(PROFILE), "qualifier_sha256": sha(QUALIFIER),
              "sculta_version": "0.4.6", "parts": []}
    try:
        for part in json.loads(PROFILE.read_text())["parts"]:
            name = part["id"]
            r, ri, h = part["outer_diameter_m"]/2, part["inner_diameter_m"]/2, part["thickness_m"]
            # Use explicit segment counts and centered cutter taller than disc.
            code = (f'units("m")\n{name} = cyl(r={r},h={h},segs=128,axis=z)'
                    f' | cut(cyl(r={ri},h={4*h},segs=128,axis=z))'
                    ' | mat("brake_steel",color=(0.44,0.46,0.48),metallic=0.8,roughness=0.32)'
                    ' | smooth(angle=35)\n')
            source = out / f"{name}.sculta"
            source.write_text(code)
            glb = out / f"{name}.glb"
            run(["npx", "-y", "sculta-3d@0.4.6", "eval", "--strict",
                 "--out", str(glb)], out / f"{name}-sculta.log", source=code)
            if not glb.is_file() or glb.stat().st_size == 0:
                raise RuntimeError(f"missing GLB: {glb}")
        env = os.environ.copy()
        for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
            env.pop(key, None)
        env.update(PATH="/usr/bin:/bin", ALSOFT_DRIVERS="null",
                   BLENDER_USER_CONFIG=str(out / "blender-config"))
        run([a.blender, "-b", "--factory-startup", "--python-exit-code", "1",
             "--python", str(QUALIFIER), "--", str(PROFILE), str(out)],
            out / "blender.log", env=env)
        result = json.loads((out / "geometry.json").read_text())
        if result.get("status") != "pass":
            raise RuntimeError("geometry gate rejected")
        report.update(status="pass", parts=result["parts"], blender=result["blender"])
    except Exception as exc:
        report["error"] = str(exc)
    finally:
        report["sha256"] = {p.name: sha(p) for p in sorted(out.iterdir())
                            if p.is_file() and p.name != "qualification.json"}
        (out / "qualification.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    print(f'{report["status"]}: {out / "qualification.json"}')
    return 0 if report["status"] == "pass" else 1

if __name__ == "__main__":
    sys.exit(main())
