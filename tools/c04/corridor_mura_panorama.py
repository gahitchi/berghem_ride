# SPDX-License-Identifier: GPL-3.0-only
"""A non-playable Bergamo backdrop built from surveyed terrain and volumes."""
from collections import defaultdict

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter
import shapely
from shapely.geometry import box
import trimesh

from geo.br01_buildings import building_extrusion
from tools.c04.corridor_ground import local
from tools.c04.corridor_sources import ORIGIN, load_dtm, rows
from tools.c04.corridor_viale_objects import panel, surface

BOUNDS = (-1150., -875., 3020., 4400.)
BUILDINGS = (-760., -370., 2420., 2840.)
PALETTE = (
    (.38, .17, .11), (.30, .12, .077), (.36, .20, .14), (.29, .20, .16), (.47, .28, .18),
    (.69, .56, .39), (.60, .46, .31), (.72, .64, .54), (.54, .42, .32), (.67, .57, .45),
)


def source_bounds(bounds):
    x0, z0, x1, z1 = bounds
    return ORIGIN[0]+x0, ORIGIN[1]-z1, ORIGIN[0]+x1, ORIGIN[1]-z0


def ground_color(ds, bounds, size=2048):
    x0, z0, x1, z1 = bounds
    masks = Image.new("RGB", (size, size), (144, 143, 111))
    draw = ImageDraw.Draw(masks)
    layers = (
        ("CL_AGR_CL_AGR_SUP", (146, 151, 105)),
        ("AR_VRD_AR_VRD_SUP", (122, 136, 89)),
        ("BOSCO", (98, 115, 77)),
        ("A_TRAS", (158, 150, 131)),
        ("AC_PED", (174, 158, 138)),
        ("AC_VEI", (132, 130, 123)),
    )

    def texels(ring):
        coords = np.asarray(ring.coords)[:, :2]
        return list(map(tuple, (coords-[x0, z0])*[size/(x1-x0), size/(z1-z0)]))

    for name, color in layers:
        for _, g, _ in rows(ds, name, source_bounds(bounds)):
            for p in shapely.get_parts(local(shapely.force_2d(g))):
                draw.polygon(texels(p.exterior), fill=color)
    rng = np.random.default_rng(42)
    noise = gaussian_filter(rng.normal(0, 5, (size, size)), 1.2) + rng.normal(0, 1.2, (size, size))
    return Image.fromarray(np.uint8(np.clip(np.asarray(masks)+noise[:, :, None], 0, 255)))


def terrain(scene, ds, dtm, domain):
    x0, z0, x1, z1 = BOUNDS
    # Finer terrain at the escarpment, coarser over the distant plain.
    xx = np.unique(np.r_[np.arange(x0, -180, 30), np.arange(-180, 1470, 8), np.arange(1470, x1, 25), x1])
    zz = np.unique(np.r_[np.arange(z0, 65, 24), np.arange(65, 1250, 8), np.arange(1250, z1, 24), z1])
    xy = np.column_stack([a.ravel() for a in np.meshgrid(xx, zz)])
    heights = dtm(xy)
    idx = np.arange(len(xy)).reshape(len(zz), len(xx))
    a, b, c, d = (item.ravel() for item in (idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]))
    f = np.vstack([np.column_stack([a, c, b]), np.column_stack([a, d, c])])
    covered = shapely.covers(domain.buffer(-11), shapely.points(xy))
    f = f[np.isfinite(heights[f]).all(axis=1) & ~covered[f].all(axis=1)]
    # Extend a short way beneath the existing boundary, obscuring the
    # approximation at the join and never replacing its tyre surface.
    distance = shapely.distance(shapely.points(xy), domain)
    heights -= .18 + 2.3*np.maximum(0, 1-distance/27)
    used, indices = np.unique(f, return_inverse=True)
    mesh = surface(np.column_stack([xy[used, 0], heights[used], xy[used, 1]]), indices.reshape(-1, 3))
    uv = (xy[used]-[x0, z0])/[x1-x0, z1-z0]
    uv[:, 1] = 1-uv[:, 1]
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=trimesh.visual.material.PBRMaterial(
        name="Bergamo surveyed land cover", baseColorTexture=ground_color(ds, BOUNDS), roughnessFactor=1.,
        metallicFactor=0, doubleSided=False))
    scene.add_geometry(mesh, node_name="LiDAR terrain", geom_name="LiDAR terrain")
    return len(mesh.faces)


def distant_volume(poly, high, base, use_roof_ridge):
    xy = np.asarray(poly.exterior.coords)[:-1, :2]
    edges = np.roll(xy, -1, axis=0)
    wall = np.column_stack([np.r_[xy[:, 0], xy[:, 0]], np.r_[np.repeat(base, len(xy)), np.repeat(high, len(xy))],
                            np.r_[xy[:, 1], xy[:, 1]]])
    i = np.arange(len(xy))
    j = (i+1) % len(xy)
    out = [surface(wall, np.vstack([np.column_stack([i, j, j+len(xy)]),
                                   np.column_stack([i, j+len(xy), i+len(xy)])]))]
    if use_roof_ridge and len(xy) == 4 and len(poly.interiors) == 0:
        k = np.argmax(np.linalg.norm(edges-xy, axis=1))
        q = np.roll(xy, -k, axis=0)
        across = q[3]-q[0]
        along = q[1]-q[0]
        if abs(across @ along) < np.linalg.norm(across)*np.linalg.norm(along)*.21:
            t = min(.28, np.linalg.norm(across)/max(np.linalg.norm(along), .01)*.45)
            ridge = np.vstack([q[0]+.5*across+t*along, q[0]+.5*across+(1-t)*along])
            h = min(3.2, max(.6, np.linalg.norm(across)*.24))
            p = np.vstack([q, ridge])
            height = np.r_[np.repeat(high, 4), high+h, high+h]
            roof = np.column_stack([p[:, 0], height, p[:, 1]])
            f = np.asarray([[0, 5, 1], [0, 4, 5], [1, 5, 2], [2, 4, 3], [2, 5, 4], [3, 4, 0]])
            v = np.cross(roof[f[:, 1]]-roof[f[:, 0]], roof[f[:, 2]]-roof[f[:, 0]])[:, 1]
            f[v < 0] = f[v < 0][:, ::-1]
            return (*out, surface(roof, f))
    roof = shapely.get_parts(shapely.constrained_delaunay_triangles(poly))
    coords = shapely.get_coordinates(roof).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
    out.append(surface(np.column_stack([coords[:, 0], np.repeat(high, len(coords)), coords[:, 1]]),
                       np.arange(len(coords)).reshape(-1, 3)))
    return out


def cityscape(scene, ds, dtm, line, route_context):
    clip = box(*BUILDINGS)
    near = line.buffer(65)
    parts = defaultdict(list)
    volumes = 0
    for fid, source, attrs in rows(ds, "UN_VOL", source_bounds(BUILDINGS)):
        try:
            extrusion, relative = building_extrusion(attrs)
        except ValueError:
            continue
        coords = shapely.get_coordinates(source, include_z=True)
        if not len(coords):
            continue
        footprint = local(shapely.force_2d(source))
        center = footprint.representative_point()
        if not clip.covers(center) or route_context.covers(center) or near.intersects(footprint):
            continue
        distance = line.distance(center)
        if footprint.area < (14 if distance < 1100 else 47):
            continue
        surveyed = float(np.median(coords[:, 2])) - ORIGIN[2]
        if surveyed < -180:
            continue
        bottom = float(dtm(np.array([center.coords[0]]))[0])
        top = surveyed + extrusion if relative else extrusion - ORIGIN[2]
        if not np.isfinite(bottom) or not 1.3 < top-bottom < 125:
            continue
        tile = tuple((np.asarray(center.coords[0]) // 1050).astype(int))
        for poly in shapely.get_parts(shapely.simplify(shapely.make_valid(footprint),
                                                       .65 if distance < 950 else 1.5, preserve_topology=True)):
            if poly.geom_type != "Polygon" or poly.area < 12:
                continue
            poly = shapely.orient_polygons(poly, exterior_cw=True)
            wall, roof = distant_volume(poly, top, min(surveyed, bottom)-.4,
                                        poly.area < 385 and distance < 1400 and fid % 6 != 0)
            parts[tile, fid % 5].append(roof)
            parts[tile, 5 + fid % 5].append(wall)
            volumes += 1
    for tile in sorted({tile for tile, _ in parts}):
        batches, colors = [], []
        for color in range(len(PALETTE)):
            group = parts.get((tile, color))
            if group:
                mesh = trimesh.util.concatenate(group)
                batches.append(mesh)
                colors.append(np.repeat([np.rint(np.r_[PALETTE[color],1.]*255)], len(mesh.vertices), axis=0))
        mesh = trimesh.util.concatenate(batches)
        name = f"city {tile[0]} {tile[1]}"
        mesh.visual = trimesh.visual.ColorVisuals(mesh,vertex_colors=np.vstack(colors).astype("u1"))
        # A regular dielectric keeps the palette as vertex albedo.
        mesh.visual.material = trimesh.visual.material.PBRMaterial(name="Bergamo building fabric",
                                     roughnessFactor=.94, metallicFactor=0, doubleSided=True)
        scene.add_geometry(mesh, node_name=name, geom_name=name)
    return volumes


def canopy(scene, ds, dtm, domain):
    trees = []
    rng = np.random.default_rng(122)
    bbox = box(-560, -225, 2095, 1965)
    points = []
    for _, g, _ in rows(ds, "BOSCO", source_bounds(bbox.bounds)):
        limits = local(shapely.make_valid(shapely.force_2d(g))).intersection(bbox)
        if limits.is_empty or limits.area < 85:
            continue
        x0, z0, x1, z1 = limits.bounds
        for x in np.arange(x0, x1, 13):
            for z in np.arange(z0, z1, 13):
                points.append([x+rng.uniform(-3, 3), z+rng.uniform(-3, 3)])
        if not points:
            continue
        xy = np.asarray(points)
        use = shapely.covers(limits, shapely.points(xy))
        trees.extend(xy[use])
        points.clear()
    points = np.asarray(trees)
    if not len(points):
        return 0
    keep = ~shapely.covers(domain.buffer(-9), shapely.points(points))
    points = points[keep]
    levels = dtm(points)
    valid = np.isfinite(levels)
    points, levels = points[valid], levels[valid]
    sphere = trimesh.creation.icosphere(subdivisions=0)
    for material in range(3):
        models = []
        for (x,z), y in zip(points[material::3], levels[material::3]):
            crown = sphere.copy()
            crown.apply_scale(rng.uniform([3.8, 3., 3.8], [6.9, 6.8, 6.9]))
            crown.apply_translation([x,y+3.1,z])
            models.append(crown)
        if models:
            mesh = trimesh.util.concatenate(models)
            color = ((.32,.40,.22),(.40,.44,.25),(.29,.37,.22))[material]
            mat = trimesh.visual.material.PBRMaterial(name=f"Woodland {material}", baseColorFactor=(*color,1),
                                                      roughnessFactor=.96, metallicFactor=0)
            mesh.visual = trimesh.visual.TextureVisuals(material=mat)
            name = f"Woodland {material}"
            scene.add_geometry(mesh, node_name=name, geom_name=name)
    return len(levels)


def tower(scene, ds, dtm):
    fid = 7198
    bounds = (965.,1309.,985.,1334.)
    survey = next(local(shapely.force_2d(g)) for f,g,_ in rows(ds,"UN_VOL",source_bounds(bounds)) if f==fid)
    r = np.asarray(survey.minimum_rotated_rectangle.exterior.coords)[:4]
    center = r.mean(axis=0)
    dx,dz = r[1]-r[0],r[2]-r[1]
    w, d = np.linalg.norm(dx),np.linalg.norm(dz)
    t, n = dx/w,dz/d
    base = float(dtm(center[None,:])[0])
    pieces = (
        (w+.75, 38.3, d+.75, 19.15),
        (w+1.35, .82, d+1.35, 38.50),
        (w+1.06, 1.15, d+1.06, 39.41),
        (w*.58, 4.77, d*.58, 42.62),
        (w*.69, .48, d*.69, 44.76),
    )
    mesh = trimesh.util.concatenate([panel(center,t,n,(a,h,b),(0,base+y,0)) for a,h,b,y in pieces])
    mesh.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(
        name="Torre dei Caduti sandstone",baseColorFactor=(.50,.36,.25,1),metallicFactor=0,roughnessFactor=.94))
    scene.add_geometry(mesh,node_name="Torre dei Caduti",geom_name="Torre dei Caduti")
    return {"upper_volume_fid":fid,"height_above_terrain_m":45.}


def panorama(ds, path, domain, line, output):
    dtm = load_dtm(path, source_bounds(BOUNDS))
    land_scene = trimesh.Scene()
    land = terrain(land_scene, ds, dtm, domain)
    land_path = output / "bergamo-terrain.glb"
    land_path.write_bytes(trimesh.exchange.gltf.export_glb(land_scene, include_normals=False))
    scene = trimesh.Scene()
    volumes = cityscape(scene, ds, dtm, line, domain)
    trees = canopy(scene, ds, dtm, domain)
    memorial = tower(scene, ds, dtm)
    city_path = output / "bergamo-panorama.glb"
    city_path.write_bytes(trimesh.exchange.gltf.export_glb(scene, include_normals=False))
    return {"bounds_local_m": BOUNDS, "land_triangles": land, "building_volumes": volumes,
            "canopy_clusters": trees, "triangles": land+sum(len(g.faces) for g in scene.geometry.values()),
            "batches": 1+len(scene.geometry), "bytes": land_path.stat().st_size+city_path.stat().st_size,
            "torre_dei_caduti": memorial, "collision": False}
