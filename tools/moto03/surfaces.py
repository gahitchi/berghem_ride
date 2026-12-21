# SPDX-License-Identifier: GPL-3.0-only
"""Blender 5.3 helpers. Public geometry arguments in mm. Native objects in metres."""

import bmesh
import bpy as b
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def metres(xyz):
    return Vector(xyz) * 0.001


def node(key, data=None, parent=None, xyz=(0, 0, 0)):
    obj = b.data.objects.new(key, data)
    b.context.scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = metres(xyz)
    obj["component_id"] = key
    return obj


def surface(key, verts, faces, mat, parent, xyz=(0, 0, 0)):
    mesh = b.data.meshes.new(key)
    mesh.from_pydata([metres(v) for v in verts], [], faces)
    mesh.update()
    assert not mesh.validate(), key
    mesh.materials.append(mat)
    return node(key, mesh, parent, xyz)


def from_cad(key, part, mat, parent):
    obj = surface(key, part["vertices_mm"], part["faces"], mat, parent)
    # Keep sharp cap rims and smooth only the cylindrical or swept walls.
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for edge in bm.edges:
        edge.smooth = edge.calc_face_angle(0) < 0.42
    for face in bm.faces:
        face.smooth = True
    bm.to_mesh(obj.data)
    bm.free()
    return obj


def cage(key, sections, mat, parent, xyz, level=3):
    n, m = len(sections), len(sections[0])
    assert n >= 2 and m >= 2 and all(len(row) == m for row in sections)
    quads = [(i, i + 1, i + 1 + m, i + m) for i in range((n - 1) * m) if i % m < m - 1]
    obj = surface(key, [p for row in sections for p in row], quads, mat, parent, xyz)
    uv = obj.data.uv_layers.new(name="UVMap")
    for loop in obj.data.loops:
        j, i = divmod(loop.vertex_index, m)
        uv.data[loop.index].uv = (0.02 + 0.96 * i / (m - 1), 0.02 + 0.96 * j / (n - 1))
    for f in obj.data.polygons:
        f.use_smooth = True
    mod = obj.modifiers.new("Limit surface", "SUBSURF")
    mod.levels = mod.render_levels = level
    return obj


def hose(key, points, radius, mat, parent, spline="BEZIER"):
    data = b.data.curves.new(key, "CURVE")
    data.dimensions = "3D"
    data.resolution_u = 12
    data.bevel_depth = radius * 0.001
    data.bevel_resolution = 4
    data.use_fill_caps = True
    curve = data.splines.new(spline)
    if spline == "BEZIER":
        curve.bezier_points.add(len(points) - 1)
        for p, v in zip(curve.bezier_points, points):
            p.co = metres(v)
            p.handle_left_type = p.handle_right_type = "AUTO"
    else:
        curve.points.add(len(points) - 1)
        curve.use_endpoint_u = True
        for p, v in zip(curve.points, points):
            p.co = (*metres(v), 1)
    data.materials.append(mat)
    return node(key, data, parent)


def smooth_nodes(obj):
    mod = obj.modifiers.new("Smooth tubing", "NODES")
    tree = b.data.node_groups.new("Tube normals", "GeometryNodeTree")
    mod.node_group = tree
    for direction in ("INPUT", "OUTPUT"):
        tree.interface.new_socket(
            name="Geometry", in_out=direction, socket_type="NodeSocketGeometry"
        )
    src = tree.nodes.new("NodeGroupInput")
    dst = tree.nodes.new("NodeGroupOutput")
    smooth = tree.nodes.new("GeometryNodeSetShadeSmooth")
    tree.links.new(src.outputs[0], smooth.inputs[0])
    tree.links.new(smooth.outputs[0], dst.inputs[0])


def evaluated(obj):
    dg = b.context.evaluated_depsgraph_get()
    return b.data.meshes.new_from_object(
        obj.evaluated_get(dg), depsgraph=dg, preserve_all_data_layers=True
    )


def tree(mesh, transform=None):
    verts = [transform @ v.co if transform is not None else v.co for v in mesh.vertices]
    return BVHTree.FromPolygons(verts, [f.vertices[:] for f in mesh.polygons])


def inspect(mesh, closed=True):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    open_edges = sum(not e.is_manifold for e in bm.edges)
    bad = sum(e.is_manifold and not e.is_contiguous for e in bm.edges)
    volume = bm.calc_volume(signed=True) * 1e9
    bm.free()
    t = tree(mesh)
    faces = [set(f.vertices) for f in mesh.polygons]
    crossings = sum(i < j and not faces[i] & faces[j] for i, j in t.overlap(t))
    zero = sum(f.area < 1e-14 for f in mesh.loop_triangles)
    assert not (zero or bad or crossings), (mesh.name, zero, bad, crossings)
    if closed:
        assert not open_edges and volume > 0, (mesh.name, open_edges, volume)
    return {
        "triangles": len(mesh.loop_triangles),
        "nonmanifold": open_edges,
        "inconsistent": bad,
        "degenerate": zero,
        "self_intersections": crossings,
        "volume_mm3": volume,
    }


def deviation(a, bmesh_data):
    def distances(src, dst):
        bvh = tree(dst)
        samples = [v.co for v in src.vertices] + [f.center for f in src.polygons]
        return [1000 * bvh.find_nearest(p)[3] for p in samples]

    d = np.array(distances(a, bmesh_data) + distances(bmesh_data, a))
    return {
        "samples": len(d),
        "p95_mm": float(np.percentile(d, 95)),
        "max_mm": float(d.max()),
        "rms_mm": float(np.sqrt((d * d).mean())),
    }


def uv_check(mesh):
    uv = np.array([v.uv[:] for v in mesh.uv_layers.active.data])
    tri = uv[[t.loops[:] for t in mesh.loop_triangles]]
    e, f = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    areas = (e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]) / 2
    assert uv.min() >= 0 and uv.max() <= 1 and areas.min() > 0
    return float(areas.sum())


def shell_atlas(mesh):
    """Two chart rows plus one seam along the perimeter of a single solidified disk."""
    uv = mesh.uv_layers.active.data
    count = len(mesh.vertices) // 2
    sides = {}
    for face in mesh.polygons:
        if max(face.vertices) < count or min(face.vertices) >= count:
            back = min(face.vertices) >= count
            for i in face.loop_indices:
                u, v = uv[i].uv
                uv[i].uv = (u, 0.93 - 0.435 * v if back else 0.01 + 0.435 * v)
        else:
            top = [i for i in face.vertices if i < count]
            a, bottom = top
            if (list(face.vertices).index(a) + 1) % 4 != list(face.vertices).index(
                bottom
            ):
                a, bottom = bottom, a
            sides[a] = (
                bottom,
                face,
                (mesh.vertices[a].co - mesh.vertices[bottom].co).length,
            )
    total = sum(x[2] for x in sides.values())
    start = k = min(sides)
    arc = 0
    while k in sides:
        next_k, face, length = sides.pop(k)
        for i in face.loop_indices:
            vertex = mesh.loops[i].vertex_index
            u = arc + (length if vertex % count == next_k else 0)
            uv[i].uv = (0.02 + 0.96 * u / total, 0.955 if vertex < count else 0.985)
        k = next_k
        arc += length
    assert start == k and not sides
    return uv_check(mesh)


def profile(mesh):
    """Measure upper surface at 1 mm spacing, using the same BVH as the gap check."""
    target = tree(mesh)
    z = np.array(
        [
            1000 * target.ray_cast(metres((x, 0, 50)), Vector((0, 0, -1)))[0].z
            for x in range(-40, 41)
        ]
    )
    slope = np.gradient(z)
    curvature = np.gradient(slope) / (1 + slope**2) ** 1.5
    mirror = float(abs(z - z[::-1]).max())
    assert mirror < 0.001 and np.isfinite(curvature).all()
    return {
        "symmetric_max_mm": mirror,
        "curvature_max_per_mm": float(abs(curvature).max()),
        "slope_step_max": float(abs(np.diff(slope)).max()),
        "crown_mm": float(z[40] - z[0]),
    }


def seam(a, b, tangent, normal):
    """Corresponding edge samples (m), common frame, unit cross-gap and surface axes."""
    offsets = (np.asarray(b) - np.asarray(a)) * 1000
    assert len(offsets) and np.allclose(
        np.array([tangent, normal]) @ np.array([tangent, normal]).T, np.eye(2)
    )
    gap = offsets @ tangent
    return {
        "gap_mean_mm": float(gap.mean()),
        "gap_min_mm": float(gap.min()),
        "flush_max_mm": float(abs(offsets @ normal).max()),
    }
