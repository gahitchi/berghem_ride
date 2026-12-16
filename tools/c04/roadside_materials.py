# SPDX-License-Identifier: GPL-3.0-only
"""Metric PBR surfaces for the C04 roadside GLBs."""
from dataclasses import dataclass
from functools import lru_cache
import math

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter
from scipy.spatial import Voronoi
import trimesh


@dataclass(frozen=True)
class Surface:
    span: float
    color: tuple
    roughness: float
    relief_m: float
    bond: tuple | None = None


SURFACES = {
    # Metres per repeat. Geometry and paved lithology are specified independently.
    "cobbles": Surface(3.2, (122, 114, 102), .86, .006, (32, 29, .10, .35)),
    "setts": Surface(3.2, (123, 113, 110), .85, .004, (27, 21, .11, .26)),
    "masonry": Surface(4.0, (123, 113, 99), .89, .017, (13, 19, .13, .57)),
    "slab": Surface(3.2, (134, 133, 124), .84, .003, (6, 8, .035, .12)),
    "kerbstone": Surface(2.4, (139, 137, 126), .83, .003, (4, 3, .035, .09)),
    "asphalt": Surface(3.2, (75, 74, 71), .90, .002),
    "mortar": Surface(2.0, (104, 98, 86), .93, .002),
    "plaster": Surface(3.2, (191, 176, 151), .91, .0014),
    "concrete": Surface(2.4, (141, 138, 126), .88, .002),
    "gravel": Surface(2.4, (121, 111, 95), .93, .005, (68, 61, .22, .62)),
    "soil": Surface(3.2, (107, 101, 80), .96, .005),
    "moss": Surface(2.4, (90, 100, 64), .95, .003),
}

SIZE = 1024


def noise(rng, cycles):
    """Band-limited and periodic, including across tile boundaries."""
    field = rng.normal(size=(SIZE, SIZE)).astype(np.float32)
    result = gaussian_filter(field, SIZE / (cycles * 4), mode="wrap")
    return np.tanh(result / max(float(result.std()), 1e-8))


def cobble_cells(rng, columns, rows, joint, irregularity):
    # The tessellation fixes the spacing between irregular neighbouring
    # cobbles. Repeating the seed positions makes the joints periodic.
    grid = np.asarray(np.meshgrid(np.arange(columns), np.arange(rows)), dtype=float).reshape(2, -1).T
    grid[:, 0] += .5 * (grid[:, 1] % 2)
    grid += .5 + rng.uniform(-irregularity, irregularity, grid.shape)
    points = grid * [SIZE / columns, SIZE / rows]
    shifts = np.array([(0, 0), *[(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j]]) * SIZE
    cells = Voronoi(np.concatenate([points + shift for shift in shifts]))
    for i, center in enumerate(points):
        vertices = cells.vertices[cells.regions[cells.point_region[i]]]
        vertices = center + (vertices - center) * rng.uniform(1 - joint * 1.7, 1 - joint * .65)
        next_vertices = np.roll(vertices, -1, axis=0)
        # Chamfer corners without making stones circular or leaving wide joints.
        yield np.stack((.80 * vertices + .20 * next_vertices,
                        .20 * vertices + .80 * next_vertices), axis=1).reshape(-1, 2)


def coursed_cells(rng, columns, rows, joint, irregularity):
    heights = rng.uniform(1 - .52 * irregularity, 1 + .52 * irregularity, rows)
    levels = np.r_[0, np.cumsum(heights / heights.sum() * SIZE)]
    for row in range(rows):
        widths = rng.uniform(1 - .75 * irregularity, 1 + .75 * irregularity, columns)
        edges = np.r_[0, np.cumsum(widths / widths.sum() * SIZE)] + (row % 2) * SIZE / columns / 2
        for col in range(columns):
            cx = (edges[col] + edges[col + 1]) / 2
            cy = (levels[row] + levels[row + 1]) / 2
            wx = (edges[col + 1] - edges[col]) * (1 - joint)
            wy = (levels[row + 1] - levels[row]) * (1 - joint) * rng.uniform(1 - .12 * irregularity, 1)
            a = .40 - .18 * irregularity
            points = np.array([[-a, -.5], [a, -.5], [.5, -a], [.5, a],
                               [a, .5], [-a, .5], [-.5, a], [-.5, -a]])
            points += rng.uniform(-.12, .12, points.shape) * irregularity
            yield points * [wx, wy] + [cx, cy]


def wrap_axis(low, high):
    return [0] + ([SIZE] if low < 0 else []) + ([-SIZE] if high >= SIZE else [])


def bond_fields(rng, spec):
    columns, rows, _, _ = spec.bond
    mask = Image.new("I", (SIZE, SIZE))
    draw = ImageDraw.Draw(mask)
    shades = [0.]
    heights = [0.]
    cell_builder = cobble_cells if spec is SURFACES["cobbles"] else coursed_cells
    for index, points in enumerate(cell_builder(rng, *spec.bond), start=1):
        shades.append(float(rng.normal(0, 6 if spec is SURFACES["cobbles"] else 8)))
        heights.append(float(rng.uniform(.78, 1.15)))
        for dx in wrap_axis(points[:, 0].min(), points[:, 0].max()):
            for dy in wrap_axis(points[:, 1].min(), points[:, 1].max()):
                draw.polygon([tuple(p) for p in points + [dx, dy]], fill=index)
    cells = np.asarray(mask)
    stone = cells != 0
    padded = np.pad(stone, 24, mode="wrap")
    distance = distance_transform_edt(padded)[24:-24, 24:-24]
    bevel = np.clip(distance / (SIZE / max(columns, rows)) / .16, 0, 1)
    bevel = bevel * bevel * (3 - 2 * bevel)
    return stone, bevel, np.asarray(shades)[cells], np.asarray(heights)[cells]


def byte(field):
    return np.uint8(np.rint(np.clip(field, 0, 255)))


@lru_cache(maxsize=len(SURFACES))
def material_maps(name):
    """Offline maps are project-authored and serve as replaceable proxies."""
    spec = SURFACES[name]
    rng = np.random.default_rng(1400 + list(SURFACES).index(name))
    broad = noise(rng, 6)
    mineral = noise(rng, 54)
    grain = noise(rng, 220)
    tone = 4 * broad + 5 * mineral + 4 * grain
    color = np.asarray(spec.color) + tone[:, :, None]
    height = spec.relief_m * (.11 * broad + .21 * mineral + .09 * grain)
    roughness = spec.roughness + .029 * mineral + .021 * broad
    ao = np.full((SIZE, SIZE), 1.)
    if spec.bond:
        stone, bevel, stone_tone, level = bond_fields(rng, spec)
        grout_drop = 25 if name in {"cobbles", "masonry", "gravel"} else 18
        color += (stone_tone - grout_drop * ~stone)[:, :, None]
        color[:, :, 0] += stone_tone * .11
        color[:, :, 2] -= stone_tone * .12
        height += spec.relief_m * bevel * level
        roughness += .049 * ~stone - .029 * bevel
        ao -= .29 * ~stone + .13 * stone * (1 - bevel)
    height = gaussian_filter(height, .8, mode="wrap")
    derivative = SIZE / (2 * spec.span)
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * derivative
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * derivative
    normal = np.dstack((-dx, dy, np.ones_like(dx)))
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    return {
        "albedo": Image.fromarray(byte(color)),
        "normal": Image.fromarray(byte((normal + 1) * 127.5)),
        "orm": Image.fromarray(byte(255 * np.dstack((ao, roughness, np.zeros_like(ao))))),
        "height": Image.fromarray(np.uint16(np.rint((height - height.min()) / np.ptp(height) * 65535))),
    }


@lru_cache(maxsize=32)
def material(name, resolution=None, double_sided=False):
    if name == "iron":
        return trimesh.visual.material.PBRMaterial(
            name=name, baseColorFactor=(.063, .067, .064, 1.),
            metallicFactor=.25, roughnessFactor=.65)
    resolution = resolution or (1024 if name in {"cobbles", "masonry"} else 512)
    maps = {channel: map_image.resize((resolution, resolution), Image.Resampling.LANCZOS)
            for channel, map_image in material_maps(name).items() if channel != "height"}
    return trimesh.visual.material.PBRMaterial(
        name=name, baseColorTexture=maps["albedo"], normalTexture=maps["normal"],
        metallicRoughnessTexture=maps["orm"], occlusionTexture=maps["orm"],
        metallicFactor=0, roughnessFactor=1, doubleSided=double_sided)


def texture(mesh, name, *, wall=False, uv=None, resolution=None, double_sided=False):
    """Use planar ground coordinates or vertical projection in metres."""
    if name == "iron":
        mesh.visual = trimesh.visual.TextureVisuals(material=material(name))
        return mesh
    if uv is None:
        if wall:
            # Split faces to orient side UVs along their horizontal tangents.
            verts = mesh.vertices[mesh.faces]
            n = trimesh.triangles.cross(verts)
            planar = np.linalg.norm(n[:, [0, 2]], axis=1)
            use_top = np.abs(n[:, 1]) >= planar
            tangent = np.column_stack((n[:, 2], -n[:, 0]))
            tangent /= np.maximum(planar[:, None], 1e-12)
            u = np.einsum("fvi,fi->fv", verts[:, :, [0, 2]], tangent)
            uv = np.stack((np.where(use_top[:, None], verts[:, :, 0], u),
                           np.where(use_top[:, None], -verts[:, :, 2], verts[:, :, 1])), axis=-1).reshape(-1, 2)
            mesh = trimesh.Trimesh(verts.reshape(-1, 3), np.arange(len(uv)).reshape(-1, 3), process=False)
        else:
            angle = math.radians(13)
            rot = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
            uv = mesh.vertices[:, [0, 2]] @ rot
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv / SURFACES[name].span, material=material(name, resolution, double_sided))
    return mesh
