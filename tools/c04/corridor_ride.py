# SPDX-License-Identifier: GPL-3.0-only
"""Run the existing native powered follower on a staged C04 corridor."""
import argparse
import json
from pathlib import Path
import subprocess

from geo.archive import digest
from tools.c04.ride_session import CORRIDOR_KIND


def run(session, runner, output, ticks, *, diagnostic=None, rider_steering=False):
    manifest = json.loads((session / "manifest.json").read_bytes())
    if manifest["kind"] != CORRIDOR_KIND or manifest["production_admitted"] is not False:
        raise ValueError("expected a staged C04 corridor")
    route = session / "route.geojson"
    easting, northing, _ = manifest["origin_east_north_height"]
    features = json.loads(route.read_bytes())["features"]
    points = []
    for feature in features:
        if feature["properties"]["role"] != "primary":
            continue
        for e, n in feature["geometry"]["coordinates"]:
            point = e-easting, northing-n
            if not points or point != points[-1]:
                points.append(point)

    start = manifest["start_part"]
    spawn = manifest["spawn"]
    if diagnostic:
        points = diagnostic["points"]
        start = diagnostic["start_part"]
        spawn = diagnostic["spawn"]
    for part in manifest["parts"]:
        mesh = session / part["id"] / "mesh.brmesh"
        if digest(mesh) != part["payload_sha256"]:
            raise ValueError(f'ground digest for {part["id"]}')
    facade = None
    facade_sha = None
    for key, name in (("castle_facade_sha256", "castle-facades.brmesh"),
                      ("hills_facade_sha256", "west-hills-facades.brmesh"),
                      ("mura_facade_sha256", "mura-facades.brmesh"),
                      ("corridor_facade_sha256", "corridor-facades.brmesh")):
        if key in manifest:
            facade = session / name
            facade_sha = manifest[key]
            break
    if facade_sha and digest(facade) != facade_sha:
        raise ValueError("corridor facade digest")

    output.mkdir(parents=True, exist_ok=False)
    track = output / "track.txt"
    track.write_text("".join(f"{x} {z}\n" for x, z in points))
    spawn = ",".join(map(str, spawn))
    command = [str(runner.resolve()), str(session / start / "mesh.brmesh"), str(ticks), "0",
               f"--road-spawn={spawn}", "--lean-assist", "--powered-cycle",
               "--require-all-triangles", f"--track-path={track}"]
    command.extend(f'--corridor-part={session}/{part["id"]}/mesh.brmesh'
                   for part in manifest["parts"] if part["id"] != start)
    if facade_sha:
        command.append(f"--facade-mesh={facade}")
    if rider_steering:
        command.append("--rider-steering")
    stops = diagnostic.get("scheduled_stops", []) if diagnostic else []
    if stops:
        schedule = output / "stops.txt"
        schedule.write_text("".join(f"{row['station_m']}\n" for row in stops))
        command.append(f"--stops-path={schedule}")
    trajectory = output / "trajectory.jsonl"
    log = output / "native.log"
    with trajectory.open("wb") as stream, log.open("wb") as errors:
        subprocess.run(command, stdout=stream, stderr=errors, check=True)

    ending = None
    maximum = 0.
    with trajectory.open() as stream:
        for record in stream:
            reading = json.loads(record)
            if "route" in reading:
                ending = reading
                maximum = max(maximum, reading["route"]["along_m"])
    if ending is None:
        raise ValueError("native run produced no route telemetry")
    native_lines = log.read_text().splitlines()
    _, driven, front, rear, front_gap, rear_gap = next(
        line.split() for line in native_lines if line.startswith("CORRIDOR_CONTACT "))
    report = {
        "command": command, "route_sha256": digest(route), "maximum_along_m": maximum,
        "stop": ending["route"]["stop"], "remaining_m": ending["route"]["remaining_m"],
        "stop_reason": ending["route"].get("stop_reason"),
        "ending_position_local_m": ending["position"],
        "powered_ticks": int(driven), "wheel_contact_ticks": [int(front), int(rear)],
        "longest_contact_gap_ticks": [int(front_gap), int(rear_gap)],
        "facade_collision_loaded": ending["facade_collision_loaded"], "rider_steering": rider_steering,
        "completed": ending["route"]["stop"] and ending["route"]["remaining_m"] <= 1.5,
    }
    if diagnostic:
        report["diagnostic"] = {key: value for key, value in diagnostic.items() if key != "points"}
    if stops:
        events = []
        for line in native_lines:
            if not line.startswith(("RIDER_STOP ", "RIDER_RESTART ")):
                continue
            kind, index, tick, station, speed = line.split()
            events.append({"kind": kind, "name": stops[int(index)]["name"], "tick": int(tick),
                           "station_m": float(station), "speed_m_s": float(speed)})
        report["stop_events"] = events
        report["completed"] &= [event["name"] for event in events if event["kind"] == "RIDER_RESTART"] == [
            row["name"] for row in stops]
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    (output / "summary.json").write_text(encoded)
    print(encoded, end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--runner", type=Path, default=Path("build-zone/br_jolt_bike_runner"))
    parser.add_argument("--ticks", type=int, default=775000)
    args = parser.parse_args()
    run(args.session, args.runner, args.output, args.ticks)


if __name__ == "__main__":
    main()
