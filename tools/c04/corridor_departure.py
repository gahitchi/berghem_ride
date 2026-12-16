# SPDX-License-Identifier: GPL-3.0-only
"""Build the Funicolare and Viale scenery layer over a staged C04 corridor."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

import numpy as np
from osgeo import ogr, osr
from PIL import Image, ImageDraw, ImageFont
import shapely
from shapely.geometry import LineString, Point, shape
import trimesh

from geo.archive import digest
from geo.br01_buildings import building_extrusion, shell
from geo.world_mesh import decode
from tools.c04 import aerial_inspection as aerial
from tools.c04 import collision_condition as codec, corridor_viale_objects as objects
from tools.c04.cached_aerial import srs
from tools.c04.corridor_ground import KIND, ORIGIN, local, render
from tools.c04.corridor_heights import STATION_FRONTAGE, station_forecourt, station_frame
from tools.c04.corridor_materials import material_tile
from tools.c04.corridor_sources import DBGT, road_surface, rows, write_json
from tools.c04.integrated_terrain import ground_sampler, mesh_arrays, write_mesh

STATION = {24961, 24610, 16260}
ATTRIBUTION = "Regione Lombardia DBGT, CC BY 4.0, adapted volume and tree geometry"
REFERENCE = "https://www.agenziatplbergamo.it/images/documents/Consult_beni/Relazione-ex-Mis2.6_DelART-49_20190424-All-1_r0-s.pdf#page=6"
COLORS = {
    "plaster": (.66, .53, .36, 1),
    "station_plaster": (.86, .83, .71, 1),
    "terracotta": (.46, .22, .13, 1),
    "station_roof": (.33, .29, .23, 1),
    "canopy": (.16, .18, .16, 1),
    "glazing": (.09, .12, .12, 1),
    "frame": (.32, .30, .25, 1),
    "tree_trunk": (.28, .20, .13, 1),
    "tree_crown": (.25, .35, .12, 1),
    "tree_crown_shade": (.18, .28, .10, 1),
    "warm_plaster": (.79, .64, .48, 1),
    "pale_plaster": (.82, .76, .64, 1),
    "stone_base": (.45, .40, .32, 1),
    "shutter": (.20, .25, .20, 1),
    "paint": (.88, .86, .76, 1),
    "stone_trim": (.71, .67, .57, 1),
    "vault": (.29, .26, .21, 1),
    "lamp": (.20, .23, .20, 1),
    "lamp_glass": (.86, .82, .66, 1),
    "copper": (.30, .43, .37, 1),
    "crown_light": (.32, .43, .17, 1),
    "cypress": (.18, .27, .13, 1),
    "gate_marble": (.89, .83, .74, 1),
}


def sources(session, audit, dbgt):
    manifest = json.loads((session / "manifest.json").read_bytes())
    report = json.loads((session / "geography.json").read_bytes())
    if (manifest["kind"] != KIND or manifest["production_admitted"]
            or manifest["origin_east_north_height"] != list(ORIGIN)
            or manifest["geography_sha256"] != digest(session / "geography.json")
            or report["source_audit_sha256"] != digest(audit / "source-audit.json")
            or report["source_axes_sha256"] != digest(session / "route.geojson")
            or manifest["source_member_sha256"] != DBGT or digest(dbgt) != DBGT
            or manifest.get("departure_sha256")):
        raise ValueError("unexpected departure inputs")
    return manifest


def station_frontage(scene, groups, station, ground):
    edge = local(LineString(STATION_FRONTAGE))
    if shapely.difference(edge, station.boundary.buffer(.06)).length > .01:
        raise ValueError("station frontage does not align with surveyed volume")
    middle, tangent, front = station_frame()
    if station.covers(Point(middle + front)):
        raise ValueError("station forecourt faces surveyed interior")
    yy = float(ground(np.array([middle + front * .45]))[0]) + .035

    def position(width, y, depth):
        x, z = middle + tangent * width + front * depth
        return [x, yy + y, z]

    def panel(material, width, height, depth, at):
        groups[material].append(objects.panel(middle, tangent, front, (width, height, depth),
                                              (at[0], yy+at[1], at[2])))

    panel("station_plaster", 10.1, 4.65, .33, (-.35, 2.14, .12))
    panel("stone_base", 10.1, .34, .42, (-.35, .12, .14))
    panel("station_plaster", 10.45, .17, .50, (-.35, 4.42, .18))
    panel("canopy", 6.7, .17, 2.85, (.10, 2.90, 1.48))
    for offset in (-3.05, 3.25):
        panel("canopy", .096, 2.83, .096, (offset, 1.42, 2.76))
    for offset in (-1.52, 0, 1.52):
        panel("frame", 1.43, 2.65, .07, (offset, 1.29, .30))
        panel("glazing", 1.24, 2.42, .07, (offset, 1.30, .34))
        panel("stone_trim", 1.24, .038, .032, (offset, 2.11, .385))
    for offset in (-4.2, 3.85):
        panel("frame", 1.18, 1.46, .06, (offset, 1.40, .31))
        panel("glazing", 1.00, 1.26, .07, (offset, 1.4, .35))
        panel("stone_trim", 1.35, .11, .25, (offset, .70, .31))
    panel("canopy", 1.45, .30, .10, (3.85, 2.44, .36))
    for offset in (-4.65, 4.22):
        objects.wall_lantern(groups, middle, tangent, front, offset, yy+2.67, .35)

    # Author the lettering directly at readable resolution using Pillow's
    # bundled font. The external reference supplies appearance, not pixels.
    sign = Image.new("RGB", (768, 96), (224, 219, 201))
    draw = ImageDraw.Draw(sign)
    font = ImageFont.load_default(size=51)
    lettering = "FUNICOLARE CITTA ALTA"
    ink = (46, 46, 37)
    left = (sign.width - draw.textlength(lettering, font=font)) / 2
    draw.text((left, 48), lettering, font=font, fill=ink, anchor="lm")
    accent = left + draw.textlength("FUNICOLARE CITT", font=font) + draw.textlength("A", font=font) / 2
    cap_top = draw.textbbox((left, 48), lettering, font=font, anchor="lm")[1]
    draw.line(((accent - 5, cap_top - 11), (accent + 3, cap_top - 4)), fill=ink, width=3)
    v = [position(x, y, .30) for x, y in ((-3.65, 3.34), (3.65, 3.34), (3.65, 4.10), (-3.65, 4.10))]
    mat = trimesh.visual.material.PBRMaterial(name="station lettering", baseColorTexture=sign,
                                             metallicFactor=0, roughnessFactor=.85, doubleSided=True)
    mesh = trimesh.Trimesh(vertices=v, faces=[[0, 1, 2], [0, 2, 3]], process=False,
                           visual=trimesh.visual.TextureVisuals(uv=[[0, 0], [1, 0], [1, 1], [0, 1]],
                                                               material=mat))
    scene.add_geometry(mesh, node_name="Funicolare Città Alta lettering")
    return yy + ORIGIN[2]


def corridor_floor(session, manifest, area):
    vertices, faces, road_triangles, presentations = [], [], [], []
    window = local(area)
    offset = 0
    for part in manifest["parts"]:
        if part["id"].startswith("colle-aperto"):
            continue
        path = session / part["id"] / "mesh.brmesh"
        if digest(path) != part["payload_sha256"]:
            raise ValueError(f'ground identity for {part["id"]}')
        v, f = mesh_arrays(decode(path.read_bytes()))
        if not window.intersects(shapely.box(*v[:, [0, 2]].min(axis=0), *v[:, [0, 2]].max(axis=0))):
            continue
        floor = f[:part["ground_count"]]
        vertices.append(v)
        faces.append(floor[:, :3] + offset)
        offset += len(v)
        road_triangles.append(v[floor[floor[:, 4] == 1, :3]])
        presentations.append((part, v, f))
    return ground_sampler(np.vstack(vertices), np.vstack(faces)), np.vstack(road_triangles), presentations


def facade_windows(groups, vertices, faces, route, footprints):
    # Every shell wall consists of two consecutive triangles. Use its source
    # edge and checked ground-facing side to keep details off shared walls.
    for a, b in zip(faces[::2], faces[1::2]):
        wall = vertices[[*a, b[-1]]]
        xz = wall[:2, [0, 2]]
        length = np.linalg.norm(xz[1] - xz[0])
        base = max(wall[:2, 1])
        height = min(wall[2:, 1]) - base
        if length < 4.1 or height < 4.4:
            continue
        tangent = (xz[1] - xz[0]) / length
        outward = np.array([tangent[1], -tangent[0]])
        center = xz.mean(axis=0)
        if footprints.covers(Point(center + outward * .20)):
            outward *= -1
        if footprints.covers(Point(center + outward * .20)):
            continue
        distance = route.distance(Point(center))
        if distance > 36 or route.distance(Point(center + outward)) >= distance:
            continue
        bays = min(9, max(1, int(length / 2.85)))
        stories = min(5, max(1, int(height / 3.05)))
        for x in np.linspace(-length/2 + length/(2*bays), length/2 - length/(2*bays), bays):
            for floor in range(stories):
                y = base + 1.65 + floor * 3.02
                if y + .85 >= base + height:
                    continue
                groups["shutter"].append(objects.panel(center, tangent, outward, (1.22,1.52,.07), (x,y,.035)))
                groups["glazing"].append(objects.panel(center, tangent, outward, (.62,1.31,.04), (x,y,.088)))
                groups["stone_trim"].append(objects.panel(center, tangent, outward, (1.35,.105,.17), (x,y-.78,.082)))


def roadside_lights(path, route, area, occupied, ground, groups):
    project = osr.CoordinateTransformation(srs(4326), srs(7791))
    found = []
    for _, node in ET.iterparse(path, events=("end",)):
        if node.tag != "node":
            continue
        if any(tag.get("k") == "highway" and tag.get("v") == "street_lamp" for tag in node):
            east, north, _ = project.TransformPoint(float(node.get("lon")), float(node.get("lat")))
            point = Point(east, north)
            if area.covers(point) and route.distance(point) < 16 and occupied.distance(point) > .25:
                found.append((int(node.get("id")), point))
        node.clear()
    local_route = local(route)
    for _, point in found:
        point = local(point)
        center = np.array(point.coords[0])
        y = ground(center[None, :])[0]
        aim = np.array(local_route.interpolate(local_route.project(point)).coords[0]) - center
        aim /= np.linalg.norm(aim)
        across = np.array([aim[1], -aim[0]])
        groups["lamp"].append(objects.panel(center, across, aim, (.09,5.45,.09), (0,y+2.72,0)))
        groups["lamp"].append(objects.panel(center, across, aim, (.073,.10,1.15), (0,y+5.38,.54)))
        groups["lamp_glass"].append(objects.panel(center, across, aim, (.22,.106,.61), (0,y+5.34,1.13)))
    return sorted(i for i, _ in found)


def scenery_material(mesh, name):
    detail = {"terracotta": ("terracotta", 4.), "gate_stone": ("gate_stone", 3.3),
              "bastion_masonry": ("masonry", 3.9), "hill_rubble": ("rubble", 3.2),
              "plaster": ("plaster", 5.)}.get(name)
    if not detail:
        mat = trimesh.visual.material.PBRMaterial(name=name, baseColorFactor=COLORS[name],
                                                  metallicFactor=0, roughnessFactor=.88, doubleSided=True)
        return trimesh.visual.TextureVisuals(material=mat)
    kind, span = detail
    mat = trimesh.visual.material.PBRMaterial(name=name, baseColorTexture=material_tile(kind),
                                              metallicFactor=0, roughnessFactor=.9, doubleSided=True)
    uv = mesh.vertices[:, [0, 2]].copy()
    if name != "terracotta":
        uv = np.column_stack([mesh.vertices[:, 0] + .55 * mesh.vertices[:, 2], mesh.vertices[:, 1]])
    return trimesh.visual.TextureVisuals(uv=uv/span, material=mat)


def collision_mesh(path, models):
    cat = trimesh.util.concatenate(models)
    v = cat.vertices.astype("f4").astype(float)
    cross = codec.crosses(v[cat.faces])
    q_cross = codec.crosses(codec.quantized(v)[cat.faces])
    faces = cat.faces[(cross[:, 1] == 0) & (np.linalg.norm(q_cross, axis=1) > codec.MIN_CROSS)]
    used, remapped = np.unique(faces, return_inverse=True)
    f = remapped.reshape(-1, 3)
    path.write_bytes(write_mesh(ORIGIN, v[used], np.column_stack([f, np.zeros((len(f), 2), dtype=int)]), 2))
    return len(f)


def export(args):
    manifest = sources(args.session, args.audit, args.dbgt)
    report = json.loads((args.session / "geography.json").read_bytes())
    domain = shape(json.loads((args.audit / "domain.geojson").read_bytes()))
    start = json.loads((args.session / "route.geojson").read_bytes())["features"][0]
    if start["properties"]["name"] != "viale_vittorio_emanuele_ii":
        raise ValueError("departure route identity")
    route = shape(start["geometry"])
    local_route = local(route)
    station_area = Point(route.coords[0]).buffer(75)
    area = route.buffer(46).union(station_area).intersection(domain)
    ground, road_triangles, presentations = corridor_floor(args.session, manifest, area)
    ds = ogr.Open(str(args.dbgt))
    groups = defaultdict(list)
    scene = trimesh.Scene()
    buildings, trees, omissions, footprints, shells, colliders, facade_fids = [], [], [], [], [], [], []
    station = None
    if len(presentations) < 2:
        raise ValueError("Viale extends beyond the departure tile")
    paving, _ = road_surface(ds, area, "AC_VEI")
    for fid, geom, attrs in rows(ds, "UN_VOL", area.bounds):
        footprint = shapely.force_2d(geom)
        if not area.intersects(footprint) or not domain.covers(footprint):
            continue
        try:
            height, relative = building_extrusion(attrs)
            volumes = [shell(aerial.polygon([shapely.get_coordinates(ring, include_z=True).tolist()
                                            for ring in shapely.get_rings(poly)]),
                             ORIGIN, height, relative) for poly in shapely.get_parts(geom)]
        except ValueError as ex:
            omissions.append({"volume_fid": fid, "reason": str(ex)})
            continue
        facade_clear = paving.intersection(footprint).area < .035
        for volume in volumes:
            vertices, faces = mesh_arrays(volume)
            faces = faces[:, :3]
            roof = trimesh.triangles.cross(vertices[faces])[:, 1] > 1e-6
            # Only the visible footing follows the common ground where the
            # survey's sampled wall baseline sits on the bank or roof level.
            xy, locations = np.unique(vertices[:, [0, 2]], axis=0, return_inverse=True)
            top = np.full(len(xy), -np.inf)
            np.maximum.at(top, locations, vertices[:, 1])
            base = vertices[:, 1] < top[locations]
            try:
                levels = ground(xy)[locations[base]]
                vertices[base, 1] = np.minimum(vertices[base, 1], levels - .05)
            except ValueError:
                facade_clear = False
                omissions.append({"volume_fid": fid, "reason": "unresolved foundation level"})
            plaster = "station_plaster" if fid in STATION else ("plaster", "pale_plaster", "warm_plaster")[fid % 3]
            for material, subset in (
                ("station_roof" if fid in STATION else "terracotta", faces[roof]), (plaster, faces[~roof]),
            ):
                if len(subset):
                    used, indices = np.unique(subset, return_inverse=True)
                    groups[material].append(objects.surface(vertices[used], indices.reshape(-1, 3)))
            shells.append((fid, vertices, faces[~roof]))
            if facade_clear:
                colliders.append(objects.surface(vertices, faces[~roof]))
        if facade_clear:
            facade_fids.append(fid)
        if fid == 24961:
            station = local(footprint)
        footprints.append(shapely.make_valid(footprint))
        buildings.append(fid)
    if station is None or not STATION.issubset(buildings):
        raise ValueError(f"surveyed station ensemble is incomplete: {sorted(STATION - set(buildings))}")

    sill = station_frontage(scene, groups, station, ground)
    for post in groups["canopy"][1:3]:
        colliders.append(post)
    outlines = shapely.union_all(footprints)
    local_outlines = local(outlines)
    shapely.prepare(local_outlines)
    for fid, vertices, faces in shells:
        if fid not in STATION:
            facade_windows(groups, vertices, faces, local_route, local_outlines)
    obstruction = paving.union(outlines)
    shapely.prepare(obstruction)
    lamps = roadside_lights(args.osm, route, area, obstruction, ground, groups)
    gate = objects.gate(ds, route, ground, groups, colliders)
    marking_count = objects.road_marks(local_route, road_triangles, groups)
    for fid, geom, _ in rows(ds, "ALBERO", area.bounds):
        point = shapely.force_2d(geom)
        if not area.covers(point) or obstruction.distance(point) < .35:
            continue
        x, z = local(point).coords[0]
        try:
            y = float(ground(np.array([[x, z]]))[0])
        except ValueError as ex:
            omissions.append({"tree_fid": fid, "reason": str(ex)})
            continue
        size = .82 + (fid % 7) * .075
        trunk = trimesh.creation.cylinder(radius=.16 * size, height=3.0 * size, sections=7)
        trunk.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
        trunk.apply_translation([x, y + 1.5 * size, z])
        groups["tree_trunk"].append(trunk)
        for i, (dx, dy, dz) in enumerate(((0, 4.25, 0), (-.9, 3.6, .5), (1.0, 3.65, -.55))):
            crown = trimesh.creation.icosphere(subdivisions=1)
            crown.apply_scale(np.array([1.62, 1.95, 1.55]) * size)
            crown.apply_translation([x + dx * size, y + dy * size, z + dz * size])
            groups["tree_crown" if i == 0 else "tree_crown_shade"].append(crown)
        trees.append(fid)

    for material, meshes in groups.items():
        mesh = trimesh.util.concatenate(meshes)
        mesh.visual = scenery_material(mesh, material)
        scene.add_geometry(mesh, node_name=material, geom_name=material)
    blob = trimesh.exchange.gltf.export_glb(scene, include_normals=True)
    shutil.copytree(args.session, args.output,
                    ignore=lambda path, _: {"manifest.json"} if Path(path) == args.session else set())
    scenery = args.output / "funicolare-bassa.glb"
    scenery.write_bytes(blob)
    manifest["departure_sha256"] = digest(scenery)
    collision = args.output / "corridor-facades.brmesh"
    collider_triangles = collision_mesh(collision, colliders)
    manifest["corridor_facade_sha256"] = digest(collision)
    patio = station_forecourt()
    shapely.prepare(patio)
    for part, vertices, faces in presentations:
        path = args.output / part["id"] / "street-material-preview.glb"
        floor = faces[:, :3]
        labels = faces[:, 4].copy()
        centroids = vertices[floor[:part["ground_count"]]].mean(axis=1)[:, [0, 2]]
        on_patio = np.flatnonzero(shapely.covers(patio, shapely.points(centroids)))
        labels[on_patio] = 2
        render(path, vertices, floor, labels, texture_detail=True)
        part["street_sha256"] = digest(path)
    write_json(args.output / "departure.json", {
        "attribution": [ATTRIBUTION, "© OpenStreetMap contributors, ODbL 1.0 (lamp positions only)"],
        "facade_reference": REFERENCE, "bounds_epsg7791": list(area.bounds), "dbgt_member_sha256": DBGT,
        "package_source_manifest_sha256": digest(args.session / "manifest.json"),
        "osm_sha256": digest(args.osm), "glb_sha256": manifest["departure_sha256"],
        "parts": len(scene.geometry), "triangles": sum(len(g.faces) for g in scene.geometry.values()),
        "building_fids": sorted(buildings), "station_volume_fids": sorted(STATION),
        "tree_fids": sorted(trees), "lamp_node_ids": lamps, "landmark_lanterns_inferred": True,
        "paint_shapes": marking_count,
        "omissions": omissions, "scenery_collision_enabled": True, "chassis_only": True,
        "collider_sha256": manifest["corridor_facade_sha256"], "collider_triangles": collider_triangles,
        "collider_building_fids": sorted(facade_fids), "gate": gate,
        "textured_ground_parts": [part["id"] for part, _, _ in presentations],
        "estimated_door_sill_asl_m": sill, "station_apron": report["station_apron"],
        "facade_dimensions_measured": False, "tree_sizes_measured": False,
    })
    write_json(args.output / "manifest.json", manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("session", "audit", "dbgt", "osm", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    ogr.UseExceptions()
    export(parser.parse_args())


if __name__ == "__main__":
    main()
