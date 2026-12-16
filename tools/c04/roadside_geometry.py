# SPDX-License-Identifier: GPL-3.0-only
"""Swept roadside profiles using existing metric feature and level controls."""

import numpy as np

from tools.c04.corridor_mura_objects import quad, xyz
from tools.c04.corridor_viale_objects import panel, surface


def face_keys(triangles):
    """Match original exported faces at float32 precision regardless of winding."""
    return [tuple(sorted(map(tuple, tri))) for tri in np.asarray(triangles, dtype="f4")]


def beam(xy, y, width, depth):
    """Closed sloping rail with a rectangular section."""
    tangent = xy[1] - xy[0]
    normal = tangent[::-1] * [1, -1] / np.linalg.norm(tangent)
    profile = np.array([[-depth, -width], [depth, -width], [depth, width], [-depth, width]]) * .5
    rings = np.stack([xyz(p + profile[:, :1] * normal, h + profile[:, 1]) for p, h in zip(xy, y)])
    model = solid_strip(rings)
    return model


def solid_strip(rings, closed=False):
    """Connect equal-sized cross-sections, including end faces on open runs."""
    n = rings.shape[1]
    count = len(rings)
    faces = []
    for row in range(count if closed else count - 1):
        a = row * n
        b = ((row + 1) % count) * n
        for j in range(n):
            following = (j + 1) % n
            faces.extend(((a + j, b + j, a + following), (a + following, b + j, b + following)))
    if not closed:
        end = (count - 1) * n
        for j in range(1, n - 1):
            faces.extend(((0, j, j + 1), (end, end + j + 1, end + j)))
    mesh = surface(rings.reshape(-1, 3), faces)
    if mesh.volume < 0:
        mesh.invert()
    if not mesh.is_watertight or np.min(mesh.area_faces) < 1e-8:
        raise ValueError("invalid closed roadside profile")
    return mesh


def coping(ring, crest, half_width=.21, height=.065, batter=.014):
    """Closed coping with bevelled arrises and mitered existing survey turns."""
    incoming = ring - np.roll(ring, 1, axis=0)
    outgoing = np.roll(ring, -1, axis=0) - ring
    incoming /= np.linalg.norm(incoming, axis=1, keepdims=True)
    outgoing /= np.linalg.norm(outgoing, axis=1, keepdims=True)
    n0 = incoming[:, ::-1] * [1, -1]
    n1 = outgoing[:, ::-1] * [1, -1]
    miter = (n0 + n1) / np.maximum(1. + np.einsum("ij,ij->i", n0, n1), .64)[:, None]
    profile = np.array([[-half_width, 0.], [half_width, 0.],
                        [half_width, height - batter], [half_width - batter, height],
                        [-half_width + batter, height], [-half_width, height - batter]])
    return solid_strip(np.stack([xyz(ring + miter * s, crest + y) for s, y in profile], axis=1), closed=True)


def railing(segments, ground, *, height=1.05, spacing=.15, lower=.20, gate=False):
    """Reuse the surveyed rail line and accepted collision height at every joint."""
    models = []
    support_depth = []
    for i, (xy, floor) in enumerate(segments):
        end = floor + height
        sill = floor + lower
        models.extend((beam(xy, sill, .032, .037), beam(xy, end, .044, .049)))
        tangent = xy[1] - xy[0]
        length = np.linalg.norm(tangent)
        tangent /= length
        normal = tangent[::-1] * [1, -1]
        if gate:
            # The existing gate plane divides into two leaves at a clear joint.
            for f0, f1 in ((.04, .485), (.515, .96)):
                between = np.array([f0, f1])
                models.append(beam(xy[0] + between[:, None] * (xy[1] - xy[0]),
                                   np.interp(between, [0, 1], floor) + [.25, .98], .025, .026))
        for fraction in np.linspace(0., 1., max(2, int(np.ceil(length / spacing)) + 1))[1:-1]:
            pos = xy[0] + fraction * (xy[1] - xy[0])
            base = float(np.interp(fraction, [0, 1], sill))
            top = base + height - lower
            models.append(panel(pos, tangent, normal, (.022, top - base, .024), (0., (base + top) / 2., 0.)))
        for j in range(2 if i == 0 else 1):
            k = 1 - j
            pos = xy[k]
            base = min(float(ground(pos[None, :])[0]), floor[k]) - .025
            support_depth.append(float(floor[k] - base))
            top = end[k] + .033
            models.append(panel(pos, tangent, normal, (.070, top - base, .066), (0., (base + top) / 2., 0.)))
    return models, support_depth


def stair_sides(xy, n, level, width, support):
    """Close the exposed stair edges down to their existing terrain support."""
    sides = []
    for sign in (-1, 1):
        edge = xy + sign * n * width * .5
        floor = support(edge) - .025
        for i in range(len(xy) - 1):
            top = level[i + 1]
            lower = np.minimum(floor[i:i + 2], top - .015)
            sides.append(quad(xyz(edge[i:i + 2], lower), xyz(edge[i:i + 2], top), facing=sign * n[i]))
    return sides


def coping_section(front, back, *, thickness=.05, bevel=.009):
    """Add a bevelled top within the existing width of one surveyed wall cap."""
    rings = []
    for a, b in zip(front, back):
        across = b - a
        length = np.linalg.norm(across[[0, 2]])
        inset = bevel / length
        rings.append([a, b, b + [0, thickness - bevel, 0],
                      b - inset * across + [0, thickness, 0],
                      a + inset * across + [0, thickness, 0],
                      a + [0, thickness - bevel, 0]])
    return solid_strip(np.asarray(rings))
