# SPDX-License-Identifier: GPL-3.0-only
"""Run the Castle 04 and road-response profiles on the same instrumented course."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
from statistics import median
import subprocess

from geo.world_mesh import Mesh, encode

ROOT = Path(__file__).resolve().parents[2]


def fixture(width, start, stop, grade):
    vertices, triangles = [], []
    for z in range(start, stop + 1, 20):
        row = len(vertices)
        vertices.extend(((-width, grade * z, z, row), (width, grade * z, z, row + 1)))
        if row:
            triangles.extend(((row - 2, row, row - 1, 0, len(triangles)),
                              (row - 1, row, row + 1, 0, len(triangles) + 1)))
    return encode(Mesh((0., 0., 0.), tuple(vertices), tuple(triangles)))


def read_trace(path):
    cases = defaultdict(list)
    for line in path.read_text().splitlines():
        row = json.loads(line)
        cases[row["case"]].append(row)
    return cases


def sample(rows, t):
    return min(rows, key=lambda row: abs(row["t"] - t))


def rate(curve, begin, end, field):
    return (sample(curve, end)[field] - sample(curve, begin)[field]) / (end - begin)


def summarize(cases):
    stats = {}
    for case, rows in cases.items():
        supported = [row for row in rows if all(wheel[0] for wheel in row["wheels"])]
        result = stats[case] = {
            "samples": len(rows), "both_supported": len(supported),
            "roll_deg": [math.degrees(min(r["roll"] for r in rows)), math.degrees(max(r["roll"] for r in rows))],
            "final_roll_deg": math.degrees(rows[-1]["roll"]), "end_speed_kmh": rows[-1]["speed"] * 3.6,
            "final_roll_rate_deg_s": math.degrees(rows[-1]["roll_rate"]),
            "end_position_xz_m": rows[-1]["xz"], "peak_rpm": max(r["rpm"] for r in rows),
            "peak_speed_kmh": max(r["speed"] for r in rows) * 3.6,
            "peak_roll_rate_deg_s": math.degrees(max(abs(r["roll_rate"]) for r in rows)),
            "peak_abs_steer_deg": math.degrees(max(abs(r["wheels"][0][1]) for r in rows)),
        }
        if case.startswith("radius_"):
            steady = [r for r in supported if r["t"] >= 3.5 and r["yaw_rate"] > 0.04]
            result["median_radius_m"] = median(r["speed"] / r["yaw_rate"] for r in steady) if steady else None
            result["median_speed_kmh"] = 3.6 * median(r["speed"] for r in steady) if steady else None
            result["median_bank_error_deg"] = math.degrees(median(
                r["roll"] - math.atan(r["speed"] * r["yaw_rate"] / 9.81) for r in steady)) if steady else None
        if case in {"hill_start", "flat_start"}:
            result["advance_m"] = rows[-1]["xz"][1] - rows[0]["xz"][1]
            result["rollback_m"] = max(0., rows[0]["xz"][1] - min(r["xz"][1] for r in rows))
            result["stalled_after_start"] = any(not r["firing"] for r in rows if r["t"] > 2.2)
        if case == "turn_in":
            turning = [r for r in rows if 1.0 < r["t"] < 1.28]
            result["opposite_steer_deg"] = math.degrees(min(r["wheels"][0][1] for r in turning))
            result["opposite_yaw_rate_deg_s"] = math.degrees(min(r["yaw_rate"] for r in turning))
            result["turn_in_at_300ms_deg"] = math.degrees(sample(rows, 1.3)["roll"])
        if case == "corner_brake":
            result["brake_entry_kmh"] = sample(rows, 2.1)["speed"] * 3.6
            result["brake_exit_kmh"] = sample(rows, 2.8)["speed"] * 3.6
            result["peak_front_command"] = max(r["command"][2] for r in rows)
            result["peak_rear_command"] = max(r["command"][3] for r in rows)
        if case == "stall_restart":
            result["started"] = sample(rows, 2.2)["firing"]
            result["stalled"] = not sample(rows, 5.85)["firing"]
            result["restarted"] = sample(rows, 8.8)["firing"]
        if case == "neutral":
            result["rpm_at_end"] = sample(rows, 15.)["rpm"]
            result["rpm_at_seconds"] = {str(t): sample(rows, t)["rpm"] for t in (2., 3.3, 5., 7., 9., 11., 12., 13., 15.)}
            result["limiter_samples"] = sum(bool(r["crank"] and r["crank"]["limiter"]) for r in rows)
        if case == "gears":
            result["engaged_gears"] = sorted({r["gear"] for r in supported if r["command"][4] >= .98})
            result["full_engagement_rpm_per_gear"] = {
                gear: max(r["rpm"] for r in supported if r["command"][4] >= .98 and r["gear"] == gear)
                for gear in result["engaged_gears"]}
            result["overrun_kmh_change"] = rate(rows, 34.5, 38.5, "speed") * 4.0 * 3.6
            result["clutch_open_coast_kmh_change"] = rate(rows, 39.5, 43.5, "speed") * 4.0 * 3.6
            result["overrun_clutch_nm"] = median(
                r["crank"]["clutch_nm"] for r in rows if 34.5 <= r["t"] <= 38.5) if rows[-1]["crank"] else None
            result["max_shift_clutch_command"] = max(
                r["command"][4] for r, prev in zip(rows[1:], rows) if r["gear"] != prev["gear"])
        if rows[-1]["crank"]:
            result["peak_abs_clutch_nm"] = max(abs(r["crank"]["clutch_nm"]) for r in rows)
            # At stopped crank the 0 RPM unilateral stop can contribute to
            # measured momentum. Exclude it and the exceptional 12500 RPM ceiling.
            result["max_clutch_cap_overrun_nm"] = max(
                max(0., abs(r["crank"]["clutch_nm"]) - r["crank"]["capacity_nm"])
                for r in rows if 100. < r["rpm"] < 12495.) if any(r["rpm"] > 100. for r in rows) else 0.
    return stats


def plot(baseline, candidate, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, grid = plt.subplots(3, 2, figsize=(12, 10), layout="constrained")
    panels = [(grid[0, 0], "turn_in", "roll", "220 ms keyboard tap", "Bank (°)"),
              (grid[0, 1], "turn_in", "steer", "Steering initiation", "Front wheel steer (°)"),
              (grid[1, 0], "hold_70", "roll", "Held key, entry at 70 km/h", "Bank (°)"),
              (grid[1, 1], "slalom", "roll", "Keyboard direction changes", "Bank (°)"),
              (grid[2, 0], "neutral", "rpm", "Neutral blip and throttle cut", "Engine RPM"),
              (grid[2, 1], "gears", "rpm", "Acceleration, shifts and overrun", "Engine RPM")]
    for ax, case, field, title, ylabel in panels:
        for curves, name, color in [(baseline, "Castle 04", "#596875"), (candidate, "Road response", "#12634a")]:
            rows = curves[case]
            y = [r["wheels"][0][1] if field == "steer" else r[field] for r in rows]
            ax.plot([r["t"] for r in rows], [math.degrees(v) for v in y] if field != "rpm" else y,
                    label=name, color=color, linewidth=1.5)
        ax.set(title=title, xlabel="Time (s)", ylabel=ylabel)
        ax.grid(alpha=.22)
        ax.legend(loc="best")
        if case == "turn_in":
            ax.set_xlim(.8, 2.2)
        if case == "gears":
            ax.axvspan(34., 39., alpha=.12, color="#b87224", label="Closed throttle, engaged")
            ax.axvline(39., linewidth=.8, color="#b87224", linestyle="--")
    fig.savefig(output / "comparison.png", dpi=160)
    plt.close(fig)

    fig, grid = plt.subplots(3, 2, figsize=(12, 9), layout="constrained")
    rows = candidate["corner_brake"]
    t = [r["t"] for r in rows]
    grid[0, 0].plot(t, [r["steering_torque"] for r in rows], color="#12634a")
    grid[0, 0].set(title="Steer actuator while braking", ylabel="Torque (N m)")
    for axle, name in enumerate(("Front", "Rear")):
        grid[1, 0].plot(t, [r["wheels"][axle][5] for r in rows], label=name)
        grid[2, 0].plot(t, [r["wheels"][axle][6] for r in rows], label=name)
    grid[1, 0].set(title="Longitudinal contact", ylabel="Force (N)")
    grid[2, 0].set(title="Lateral contact", ylabel="Force (N)")
    rows = candidate["gears"]
    t = [r["t"] for r in rows]
    grid[0, 1].step(t, [r["gear"] for r in rows], where="post", label="Gear")
    grid[0, 1].set(title="Shift sequence", ylabel="Gear")
    for key, name in [("clutch_nm", "Coupled torque"), ("capacity_nm", "Upper bound")]:
        grid[1, 1].plot(t, [r["crank"][key] for r in rows], label=name, linewidth=1)
    grid[1, 1].set(title="Clutch output at crank", ylabel="Torque (N m)")
    grid[2, 1].plot(t, [r["crank"]["clutch_slip_rad_s"] for r in rows], color="#12634a")
    grid[2, 1].set(title="Relative clutch speed", ylabel="Angular speed (rad/s)")
    for ax in grid.flat:
        ax.set_xlabel("Time (s)")
        ax.grid(alpha=.22)
        if ax.get_legend_handles_labels()[1]:
            ax.legend(loc="best")
    for ax in grid[:, 0]:
        ax.set_xlim(1.0, 4.3)
    fig.savefig(output / "actuator-and-contact.png", dpi=160)
    plt.close(fig)


def run(args):
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    data = {"flat": fixture(210., -220, 220, 0.), "slope": fixture(40., -20, 100, .16),
            "straight": fixture(80., -40, 2040, 0.)}
    for name, blob in data.items():
        (output / (name + ".brmesh")).write_bytes(blob)
    frozen = args.baseline.resolve()
    source = ROOT / "game" / "qualify_motorcycle_dynamics.gd"
    # Add only the test entry point to the archival runtime. All gameplay
    # scripts and the archived binary are the Castle Review 04 originals.
    (frozen / source.name).write_bytes(source.read_bytes())
    for name, game in [("castle", frozen), ("candidate", ROOT / "game")]:
        subprocess.run([str(args.godot.resolve()), "--headless", "--path", str(game),
                        "--script", "res://" + source.name, "--",
                        *[str(output / (mesh + ".brmesh")) for mesh in data],
                        name, str(output / (name + ".jsonl"))], check=True)
    baseline, candidate = [read_trace(output / (name + ".jsonl")) for name in ("castle", "candidate")]
    stats = {name: summarize(cases) for name, cases in [("castle", baseline), ("candidate", candidate)]}
    plot(baseline, candidate, output)
    return stats


def qualification(stats):
    old, new = stats["castle"], stats["candidate"]
    neutral, gears, turn_in = new["neutral"], new["gears"], new["turn_in"]
    braking = new["corner_brake"]
    stall = new["stall_restart"]
    checks = {
        "neutral_response": neutral["rpm_at_seconds"]["3.3"] > 3300.
            and 1400. <= neutral["rpm_at_end"] <= 1600.,
        "active_rev_limiter": 10100. < neutral["peak_rpm"] < 10500. and neutral["limiter_samples"] > 0,
        "six_gears_and_clutch": gears["engaged_gears"] == list(range(1, 7))
            and gears["max_shift_clutch_command"] == 0.
            and gears["max_clutch_cap_overrun_nm"] < .05,
        "engine_braking": gears["overrun_clutch_nm"] < -.5
            and gears["overrun_kmh_change"] < gears["clutch_open_coast_kmh_change"] - 4.,
        "stall_and_restart": all(stall[name] for name in ("started", "stalled", "restarted")),
        "standing_starts": all(new[case]["advance_m"] > 4. and new[case]["rollback_m"] < .4
                               and not new[case]["stalled_after_start"] for case in ("flat_start", "hill_start")),
        "walking_speed_turn": 5. < new["tight_turn"]["roll_deg"][1] < 20.,
        "transient_steering": turn_in["opposite_steer_deg"] < -.035
            and turn_in["roll_deg"][1] > old["turn_in"]["roll_deg"][1] + 1.
            and abs(turn_in["opposite_yaw_rate_deg_s"]) < 2.2,
        "sustained_banking": all(34. < new[case]["roll_deg"][1] < 43. for case in ("hold_50", "hold_70")),
        "constant_radius": all(39. < new[case]["median_radius_m"] < 47.
                               and abs(new[case]["median_bank_error_deg"]) < 4.
                               for case in ("radius_30", "radius_50", "radius_70")),
        "direction_changes": new["slalom"]["roll_deg"][0] < -32. < 32. < new["slalom"]["roll_deg"][1],
        "combined_braking": braking["brake_entry_kmh"] - braking["brake_exit_kmh"] > 7.
            and braking["both_supported"] >= braking["samples"] - 3 and abs(braking["final_roll_deg"]) < 2.,
        "upright_recovery": all(abs(new[case]["final_roll_deg"]) < 2.5
                                for case in ("turn_in", "hold_30", "hold_50", "hold_70", "slalom")),
        "supported_manoeuvres": all(case["both_supported"] == case["samples"]
                                   for name, case in new.items() if name != "corner_brake"),
    }
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--godot", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True, help="frozen Godot game directory")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    stats = run(args)
    checks = qualification(stats)
    stats["qualification"] = checks
    (args.output / "summary.json").write_text(json.dumps(stats, indent=2, allow_nan=False) + "\n")
    failures = [name for name, passed in checks.items() if not passed]
    if failures:
        raise SystemExit("Failed dynamics checks: " + ", ".join(failures))


if __name__ == "__main__":
    main()
