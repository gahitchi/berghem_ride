# SPDX-License-Identifier: GPL-3.0-only
"""Collect review evidence, including unsuccessful probes, without promoting a build."""

import json
import sys
from collections import Counter
from pathlib import Path

import trimesh

from geo.archive import digest
from tools.c04.corridor_sources import write_json
from tools.c04.mura import CONTEXT, PARENT, SHA, STATIONS, read
from tools.c04.roadside_geometry import face_keys
from tools.c04.roadside_pass import pinned
from tools.c04.viale_receipt import check, profile
from tools.c04.viale_street import STREET


def surfaces(pkg, m):
    def faces(path):
        sc = trimesh.load_scene(path, process=False)
        return Counter(
            k
            for tag, mesh in sc.geometry.items()
            if not tag.startswith("tree_")
            for k in face_keys(mesh.triangles)
        )

    old = read(PARENT / "manifest.json")
    for field in (
        "spawn",
        "review_starts",
        "start_part",
        "departure_sha256",
        "panorama_sha256",
        "panorama_terrain_sha256",
        "castle_sha256",
        "hills_sha256",
    ):
        check(old[field] == m[field], field)
    pinned(pkg / "route.geojson", digest(PARENT / "route.geojson"))
    counts = {}
    for source, part in zip(old["parts"], m["parts"], strict=True):
        name = source["id"]
        check(name == part["id"], "part order")
        for field, file in [
            ("payload_sha256", "mesh.brmesh"),
            ("probe_sha256", "ground-probes.f32"),
        ]:
            check(part[field] == source[field], field)
            pinned(pkg / name / file, source[field])
        pinned(pkg / name / STREET, part["street_sha256"])
        path = pkg / name / STREET
        if name == "colle-aperto":
            path = pkg / "mura-arrival.glb"
            pinned(path, m["mura_arrival_sha256"])
        elif part["street_sha256"] == source["street_sha256"]:
            continue
        pinned(PARENT / name / STREET, source["street_sha256"])
        before = faces(PARENT / name / STREET)
        check(before == faces(path), name + " surface mismatch")
        counts[name] = sum(before.values())
    return counts


def gallery(folder, site, window, fits, profiles, film, failures):
    def img(path, label):
        return f'<figure><a href="{path}"><img loading="lazy" src="{path}" alt="{label}"></a><figcaption>{label}</figcaption></figure>'

    def pair(tag):
        return (
            '<div class="pair">'
            + img("accepted/" + tag + ".png", "07 · Accepted")
            + img("candidate/" + tag + ".png", "08 · Candidate")
            + "</div>"
        )

    credit = (
        '<a href="https://creativecommons.org/licenses/by-sa/3.0/">CC BY-SA 3.0</a>'
    )
    photos = [
        (
            "marble",
            "San Giacomo · Bridge",
            "MarkusMark · Public domain",
            "019BergamoPortaSGiacomo.JPG",
        ),
        (
            "vaults",
            "San Giacomo · City side",
            "MarkusMark · Public domain",
            "023BergamoPortaSGiacomo.JPG",
        ),
        (
            "alessandro",
            "Sant’Alessandro · Outer face",
            "Geobia · " + credit,
            "750BergamoPtaSAlessandro.jpg",
        ),
    ]
    blocks = [Path(__file__).with_name("mura_review.html").read_text()]
    for key, title, by, url in photos:
        f = fits[key]
        blocks.extend(
            [
                f'<h3>{title}</h3><div class="pair photo">',
                img("../refs/" + f["photo"], "Wikimedia Commons"),
                img("candidate/" + key + ".png", "08 · Centre crop"),
                f'</div><p><a href="https://commons.wikimedia.org/wiki/File:{url}">Photograph</a> by {by}. Camera fit {f["rms_px"]:.1f} px RMS at 800 × 600.</p>',
            ]
        )
    blocks.append(
        '<h2 id="ride">The native ride</h2><video controls preload="metadata" poster="candidate/rider-345.png" src="film/ride.mp4"></video>'
    )
    blocks.append(
        f"<p>Continuous chase replay from Porta Sant’Agostino to Colle Aperto. {int(film['nb_frames']):,} samples at 10 Hz. Silent, with reconstructed wheel spin. Native physics and rendering were measured separately.</p>"
    )
    blocks.append(
        '<h2 id="route">Along the avenue</h2><p>Choose a station, then open a view at full resolution. Distances are measured along the mapped road from Sant’Agostino.</p>'
    )
    blocks.append(
        "<nav>"
        + "".join(f'<a href="#s{z}">{z} m</a>' for z in site["stations"])
        + "</nav>"
    )
    for z in site["stations"]:
        blocks.extend(
            [
                f'<h3 id="s{z}">{z} m · Street</h3>',
                pair(f"street-{z:03d}"),
                "<h4>Rider</h4>",
                pair(f"rider-{z:03d}"),
            ]
        )
    blocks.append('<h2 id="details">Architecture and views</h2>')
    for k, title in [
        ("curtain", "Wall facing Bergamo Bassa"),
        ("bastion", "Bastion and terraces"),
        ("city", "Lower city"),
        ("clock", "Torre dei Caduti"),
        ("palace", "Palazzo Medolago Albani"),
        ("colle", "Colle Aperto"),
        *[(k, t) for k, t, _, _ in photos],
    ]:
        check(k in window["views"] or k in fits, k)
        blocks.extend([f"<h3>{title}</h3>", pair(k)])
    blocks.append(
        '<h2 id="timing">Rendering</h2><p>Godot 4.4.1 · Forward+ · 1920 × 1080 · RTX 4050 Laptop GPU. The two cockpit replays use identical poses with physics paused. The powered departure advances four native ticks per frame.</p><table><tr><th>Workload</th><th>FPS</th><th>Mean ms</th><th>p95 ms</th><th>Peak MiB</th></tr>'
    )
    for label, p in zip(
        ["07 replay", "08 replay", "08 powered launch"], profiles, strict=True
    ):
        blocks.append(
            f"<tr><td>{label}</td><td>{p['fps']:.1f}</td><td>{p['mean_ms']:.2f}</td><td>{p['p95_ms']:.2f}</td><td>{p['godot_peak_bytes'] / 1048576:.1f}</td></tr>"
        )
    blocks.append(
        "</table><p>Peak memory is Godot video allocation. Strict impact probes without reduced travel at 4.5 m/s include "
        + (", ".join(failures) or "none")
        + '.</p><p>Regione Lombardia DBGT and Comune di Bergamo DTM, CC BY 4.0. © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>. AGEA 2024 aerial reference. Poly Haven materials, CC0.</p></main>'
    )
    with (folder / "index.html").open("x") as f:
        f.write("\n".join(blocks))


def review(pkg, native, folder, dest):
    root = pkg.parent
    manifest = digest(pkg / "manifest.json")
    m = read(pkg / "manifest.json")
    pinned(PARENT / "manifest.json", SHA)
    pinned(pkg / "cycle08.json", m["cycle08_sha256"])
    site = read(pkg / "cycle08.json")
    check(site["parent"] == SHA and not m["production_admitted"], "preview parent")
    pinned(pkg / CONTEXT, m["mura_sha256"])
    pinned(pkg / "castle-facades.brmesh", m["castle_facade_sha256"])
    check(set(m["mura_layers"]) == set(site["layers"]), "layers")
    for k, h in m["mura_layers"].items():
        pinned(pkg / f"mura-{k}.glb", h)
        check(h == site["layers"][k]["sha256"], k)
    for k, h in site["references"].items():
        pinned(root / "refs" / k, h)
    pinned(root / "cameras/fits.json", site["fits"])
    fits = read(root / "cameras/fits.json")
    run = read(native / "results.json")
    impacts = read(native / "impacts.json")
    check(manifest == run["manifest"] == impacts["manifest"], "mixed manifests")
    check(impacts["added_faces"] == site["collision"]["added"], "collision counts")
    check(
        run["same_trace"]
        and run["trace"] == digest(native / "ride.jsonl")
        and run["final"]["stop_reason"] == "destination",
        "native ride",
    )
    check(
        run["contact"][0] > 0 and run["contact"] == [run["contact"][0]] * 3 + [0, 0],
        "contact",
    )
    smoke = root / (pkg.name + "-smoke.log")
    lines = smoke.read_text().splitlines()
    probes = [
        json.loads(line.split(" ", 1)[1])
        for line in lines
        if line.startswith("C04_NATIVE_GROUND_PROBES ")
    ]
    check(
        json.loads(lines[-1])["passed"]
        and len(probes) == 13
        and all(not row["misses"] for row in probes),
        "native smoke",
    )
    window = read(folder / "window.json")
    check(window["stations"] == STATIONS, "viewpoints")
    count = len(STATIONS) * 2 + len(fits) + len(window["views"])
    oldcams, old = profile(folder / "accepted", SHA, expected_screens=count)
    newcams, new = profile(folder / "candidate", manifest, expected_screens=count)
    _, live = profile(folder / "live", manifest)
    check(
        oldcams == newcams
        and old["gpu"] == new["gpu"] == live["gpu"]
        and old["frames"] == new["frames"] == window["last"] - window["first"] + 1,
        "matched replay",
    )
    film = folder / "film"
    movie = read(folder / "film.json")["streams"][0]
    check(
        (film / "manifest.sha256").read_text().strip() == manifest
        and "ERROR" not in (film / "renderer.log").read_text(),
        "movie source",
    )
    check(
        int(movie["nb_frames"]) == new["frames"] - 1
        and abs(float(movie["duration"]) * 10 - int(movie["nb_frames"])) < 0.1,
        "movie duration",
    )
    failures = [
        k
        for k, d in impacts["max_outward_chassis_travel"].items()
        if d["candidate_m"] >= d["accepted_m"]
    ]
    check(failures == impacts["failed_probes"], "impact log")
    result = {
        "manifest": manifest,
        "owner_accepted": False,
        "parent": SHA,
        "package": str(pkg),
        "generation": m["cycle08_sha256"],
        "layers": site["layers"],
        "arrival": site["arrival"],
        "street_face_counts_verified": surfaces(pkg, m),
        "counts": dict(
            site["counts"],
            trees=len(site["trees"]),
            frontages=len(site["detailed_edges"]),
            volumes=len({e[0] for e in site["detailed_edges"]}),
        ),
        "camera_fits": fits,
        "window": window,
        "sources": {k: read(root / "refs/sources.json")[k] for k in site["references"]},
        "references": site["references"],
        "native": run,
        "cycle07_comparison": impacts,
        "strict_impact_gate_passed": not failures,
        "smoke_sha256": digest(smoke),
        "native_ground_samples": sum(row["samples"] for row in probes),
        "rendering": "1920x1080 Godot 4.4.1 Forward+ Vulkan, uncapped, 90 warmup, cockpit trace replay, physics paused",
        "accepted": old,
        "candidate": new,
        "live_mura_east": live,
        "renderer_warnings": {
            name: [
                row
                for row in (folder / name / "renderer.log").read_text().splitlines()
                if row.startswith("WARNING:")
            ]
            for name in ("accepted", "candidate", "live", "film")
        },
        "geography": {
            "route": digest(pkg / "route.geojson"),
            "survey": m["source_member_sha256"],
            "terrain": read(pkg / "mura.json")["terrain_sha256"],
            "agea_reference": digest(
                Path("output/c04-primary-20261212/aerial-01/orthophoto.png")
            ),
            "context": m["mura_sha256"],
            "chassis": m["castle_facade_sha256"],
        },
        "movie": dict(movie, sha256=digest(film / "ride.mp4")),
    }
    gallery(folder, site, window, fits, [old, new, live], movie, failures)
    write_json(dest, result)
    if failures:
        print("Strict impact gate FAILED:", failures)


if __name__ == "__main__":
    review(*map(Path, sys.argv[1:]))
