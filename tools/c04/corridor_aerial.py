# SPDX-License-Identifier: GPL-3.0-only
"""Cache bounded AGEA WMTS tiles along the audited corridor for source review."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from osgeo import osr
import numpy as np
from PIL import Image, ImageDraw
import shapely
from shapely.geometry import shape, box
from shapely.ops import transform

from geo.archive import digest
from tools.c04 import cached_aerial as aerial
from tools.c04.agea_reference import ATTRIBUTION, METADATA
from tools.c04.corridor_sources import write_json


def review(args):
    bounds = shape(json.loads((args.audit / "domain.geojson").read_bytes()))
    op = osr.CoordinateTransformation(aerial.srs(7791), aerial.srs(3857))

    def project(x, y):
        return np.asarray(op.TransformPoints(np.column_stack([x, y])))[:, :2].T

    area = transform(project, bounds)
    args.output.mkdir(parents=True, exist_ok=False)
    cap = args.existing / "wmts.xml"
    root = ET.fromstring(cap.read_bytes())
    layer = next(l for l in root.findall(".//w:Layer", aerial.NS)
                 if l.findtext("o:Identifier", namespaces=aerial.NS) == "AgEA_Ortofoto_AgEA_2024")
    if not any(r.get("template") == aerial.TEMPLATE for r in layer.findall("w:ResourceURL", aerial.NS)):
        raise ValueError("published AGEA WMTS template changed")
    left, top = aerial.ORIGIN
    step = aerial.SIZE * aerial.SCALE
    x0, y0, x1, y1 = area.bounds
    c0, c1 = math.floor((x0 - left) / step), math.floor((x1 - left) / step)
    r0, r1 = math.floor((top - y1) / step), math.floor((top - y0) / step)
    tiles = [(r, c) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)
             if area.intersects(box(left + c * step, top - (r + 1) * step, left + (c + 1) * step, top - r * step))]
    if not 0 < len(tiles) <= 144:
        raise ValueError("corridor imagery tile budget")

    def get(tile):
        row, col = tile
        name = f"tile-{row}-{col}.img"
        path = args.output / name
        url = aerial.TEMPLATE.format(Style="default", TileMatrixSet="default028mm", TileMatrix=18,
                                     TileRow=row, TileCol=col)
        if (args.existing / name).is_file():
            shutil.copyfile(args.existing / name, path)
        else:
            aerial.fetch(url, path, 1024 * 1024)
        with Image.open(path) as src:
            img = src.convert("RGB")
        image = np.asarray(img)
        if img.size != (256, 256) or np.min(image.std(axis=(0, 1))) < 8:
            raise ValueError(f"blank or invalid imagery {name}")
        return tile, img, {"tile": name, "url": url, "sha256": digest(path)}

    canvas = Image.new("RGB", ((c1 - c0 + 1) * 256, (r1 - r0 + 1) * 256), (29, 33, 35))
    records = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for (r, c), img, record in pool.map(get, tiles):
            canvas.paste(img, ((c - c0) * 256, (r - r0) * 256))
            records.append(record)
    canvas.save(args.output / "orthophoto.png")
    draw = ImageDraw.Draw(canvas)
    paths = json.loads((args.audit / "route.geojson").read_bytes())
    for f in paths["features"]:
        xy = np.asarray(f["geometry"]["coordinates"])
        xx, yy = project(*xy.T)
        pixels = np.column_stack([(xx - (left + c0 * step)) / aerial.SCALE,
                                   ((top - r0 * step) - yy) / aerial.SCALE])
        draw.line(list(map(tuple, pixels)), fill="#ffb02e" if f["properties"]["role"] == "primary" else "#8cd9ec", width=4)
    canvas.save(args.output / "aligned-route.png")
    write_json(args.output / "receipt.json", {
        "metadata": METADATA, "attribution": ATTRIBUTION, "wmts_capabilities_sha256": digest(cap),
        "flight_year": 2024, "tile_level": 18, "geotransform_epsg3857": [
            left + c0 * step, aerial.SCALE, 0, top - r0 * step, 0, -aerial.SCALE],
        "tiles": records, "source_audit_sha256": digest(args.audit / "source-audit.json"),
        "aligned_route_sha256": digest(args.output / "aligned-route.png"),
        "orthophoto_sha256": digest(args.output / "orthophoto.png"),
        "used_in_runtime": False, "geodetic_control_verified": False})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("audit", "existing", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    review(parser.parse_args())


if __name__ == "__main__":
    main()
