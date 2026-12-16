# SPDX-License-Identifier: GPL-3.0-only
"""Index matched roadside renders and source photographs for local review."""

import argparse
from html import escape
import json
import os
from pathlib import Path


PHOTOS = [
    ("Castle access masonry", "stair-materials",
     "https://commons.wikimedia.org/wiki/File:Arco_tamponato_in_areanaria_sullo_scalone_di_accesso.jpg",
     "https://upload.wikimedia.org/wikipedia/commons/2/22/Arco_tamponato_in_areanaria_sullo_scalone_di_accesso.jpg",
     "CASTRUMCAPELLEONLUS, CC BY-SA 4.0", "Materials and access context. The source camera is unregistered."),
    ("Belvedere curtain wall", "castle-wall",
     "https://commons.wikimedia.org/wiki/File:La_cortina_e_fossato_sud_con_la_torre_circolare_Belvedere.jpg",
     "https://upload.wikimedia.org/wikipedia/commons/c/c4/La_cortina_e_fossato_sud_con_la_torre_circolare_Belvedere.jpg",
     "CASTRUMCAPELLEONLUS, CC BY-SA 4.0", "Stonework and wall profile. The two views face different directions."),
    ("Porta San Giacomo", "mura-san-giacomo",
     "https://commons.wikimedia.org/wiki/File:Bergamo_Mura_Veneziane_Porta_S.Giacomo.jpg",
     "https://upload.wikimedia.org/wikipedia/commons/7/7d/Bergamo_Mura_Veneziane_Porta_S.Giacomo.jpg",
     "Lauramagri712, CC BY-SA 4.0", "Context view for the gate and adjoining walls. The source camera is outside the route."),
]


def gallery(candidate, renders, baseline, materials):
    views = json.loads((candidate / "review-cameras.json").read_bytes())
    manifest_path = renders / "index.html"
    parts = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BergamoRide roadside review</title>
<style>
  :root {color-scheme: dark; font-family: system-ui; background: #171b20; color: #eef0f1}
  body {margin: auto; max-width: 1360px; padding: 2rem 1rem}
  a {color: #a9d8fc}
  section {margin: 2.4rem 0}
  .pair, .maps {display: grid; gap: .75rem; grid-template-columns: repeat(2, minmax(0, 1fr))}
  .maps {grid-template-columns: repeat(auto-fit, minmax(215px, 1fr))}
  figure {margin: 0}
  img {width: 100%; height: auto; display: block; border-radius: .25rem; background: #292e34}
  figcaption {padding: .4rem 0 .1rem; color: #cbd4dc}
  @media (max-width: 550px) {.pair {grid-template-columns: 1fr}}
</style>
<h1>BergamoRide roadside review</h1>
<p>Each pair uses identical camera transforms, exposure and lighting.</p>
<nav><a href="#views">Matched views</a> · <a href="#reference">Reference photographs</a> · <a href="#materials">Material previews</a></nav>
<h2 id="views">Matched views</h2>''']
    rendered = {path.name.removesuffix("-after.png") for path in renders.glob("*-after.png")}
    matched = {path.name.removesuffix("-before.png") for path in renders.glob("*-before.png")}
    if not rendered or rendered != matched or not rendered.issubset(views):
        raise ValueError("the review needs paired renders of configured viewpoints")
    for name in views:
        if name not in rendered:
            continue
        title = name.replace("-", " ").capitalize()
        parts.append(f'<section><h3>{title}</h3><div class="pair">')
        for variant, label in (("before", baseline), ("after", "Roadside candidate")):
            path = f"{name}-{variant}.png"
            parts.append(figure(path, label))
        parts.append("</div></section>")
    parts.append('<h2 id="reference">Reference photographs</h2>')
    for title, view, page, photo, credit, note in PHOTOS:
        if view not in rendered:
            continue
        parts.append(f'<section><h3>{title}</h3><p>{note}</p><div class="pair">')
        parts.append(figure(view + "-after.png", "Roadside candidate"))
        parts.append(figure(photo, credit, page))
        parts.append("</div></section>")
    if (candidate / "aerial-alignment.png").is_file():
        parts.append('<section><h3>San Vigilio from above</h3><p>Orange marks Via al Castello. Blue marks the mapped park path.</p><div class="pair">')
        for path, label in (("aerial-agea-2024.png", "AGEA 2024 orthophoto, CC BY 4.0"),
                            ("aerial-alignment.png", "Registered route and path with the same orthophoto")):
            parts.append(figure(os.path.relpath(candidate / path, renders), label))
        parts.append("</div></section>")
    parts.append('<h2 id="materials">Material previews</h2><div class="maps">')
    for path in sorted(materials.glob("material-*.png")):
        parts.append(figure(os.path.relpath(path, renders), path.stem.removeprefix("material-").capitalize()))
    parts.append("</div></html>")
    manifest_path.write_text("\n".join(parts) + "\n")


def figure(asset, caption, destination=None):
    url = escape(asset, quote=True)
    label = escape(caption)
    link = escape(destination or asset, quote=True)
    return (f'<figure><a href="{link}"><img src="{url}" alt="{label}" loading="lazy" '
            f'referrerpolicy="no-referrer"></a><figcaption>{label}</figcaption></figure>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("renders", type=Path)
    parser.add_argument("--baseline", default="Castle Review 04")
    parser.add_argument("--materials", type=Path)
    args = parser.parse_args()
    gallery(args.candidate.resolve(), args.renders.resolve(), args.baseline,
            (args.materials or args.renders).resolve())


if __name__ == "__main__":
    main()
