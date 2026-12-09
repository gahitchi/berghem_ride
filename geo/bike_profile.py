# SPDX-License-Identifier: GPL-3.0-only
"""Do not admit unverified motorcycle profiles as calibrated physics."""
import json
from pathlib import Path

REQUIRED = ("mass_kg", "wheelbase_m", "steering_rake_rad", "trail_m",
            "torque_curve", "gear_ratios", "tire_coefficients", "suspension")
def admission(profile):
    p = profile.get("parameters", {})
    missing = [k for k in REQUIRED if p.get(k) is None]
    # Calibration is a future independently reviewed gate, not a user-editable flag.
    return {"id": profile.get("id"), "missing": missing, "simulation_admitted": False,
            "reason": "C01 has no calibrated motorcycle model"}
if __name__ == "__main__":
    import sys
    print(json.dumps(admission(json.loads(Path(sys.argv[1]).read_text())), sort_keys=True))
