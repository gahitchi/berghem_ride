# SPDX-License-Identifier: GPL-3.0-only
"""Blender-side geometry qualification; seam welding is analysis only."""
import json
import math
from pathlib import Path
import sys
import bmesh
import bpy

TOL = 0.0001

def inspect(path, part):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if sys.prefix != "/usr":
        raise RuntimeError(f"unexpected Arch Python prefix: {sys.prefix}")
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.scale_length = 1.0
    if bpy.ops.import_scene.gltf(filepath=str(path), merge_vertices=False) != {"FINISHED"}:
        raise RuntimeError("GLB import failed")
    obj, = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mesh = obj.data
    world = [obj.matrix_world @ v.co for v in mesh.vertices]
    if not world or not all(math.isfinite(x) for v in world for x in v):
        raise RuntimeError("empty or nonfinite geometry")
    dims = [max(v[i] for v in world)-min(v[i] for v in world) for i in range(3)]
    center = [(max(v[i] for v in world)+min(v[i] for v in world))/2 for i in range(3)]
    rad = [math.hypot(v.x,v.y) for v in world]
    ro,ri,h = part["outer_diameter_m"]/2,part["inner_diameter_m"]/2,part["thickness_m"]
    norm = obj.matrix_world.to_3x3().inverted().transposed()
    bad_normals = 0
    for p in mesh.polygons:
        face = (norm @ p.normal).normalized()
        for i in p.loop_indices:
            corner = (norm @ mesh.corner_normals[i].vector).normalized()
            bad_normals += not (all(math.isfinite(x) for x in corner) and
                                corner.length > .99 and corner.dot(face) > 0)
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.transform(obj.matrix_world)
        before = len(bm.verts)
        # GLB may split vertices at hard normal/UV seams. Weld in diagnostic
        # copy only, preserving original render asset and sharp shading.
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1.e-7)
        bm.normal_update()
        seen = set()
        components = 0
        for v in bm.verts:
            if v in seen:
                continue
            components += 1
            stack = [v]
            while stack:
                v = stack.pop()
                if v not in seen:
                    seen.add(v)
                    stack.extend(e.other_vert(v) for e in v.link_edges)
        topology = dict(vertices=len(bm.verts),edges=len(bm.edges),faces=len(bm.faces),
                        components=components,render_vertices=before,
                        boundary_edges=sum(e.is_boundary for e in bm.edges),
                        nonmanifold_edges=sum(not e.is_manifold for e in bm.edges),
                        nonmanifold_vertices=sum(not v.is_manifold for v in bm.verts),
                        winding_errors=sum(not e.is_contiguous for e in bm.edges),
                        degenerate_faces=sum(f.calc_area()<=1.e-16 for f in bm.faces),
                        volume_m3=bm.calc_volume(signed=True))
        outer_angles = {round(math.atan2(v.co.y,v.co.x) % math.tau,5)
                        for v in bm.verts if abs(math.hypot(v.co.x,v.co.y)-ro)<1.e-6}
    finally:
        bm.free()
    expected_volume = math.pi*(ro*ro-ri*ri)*h
    checks = dict(dimensions=all(abs(x-y)<=TOL for x,y in zip(dims,(2*ro,2*ro,h))),
                  centered=all(abs(x)<=TOL for x in center),
                  bore=abs(min(rad)-ri)<=TOL,
                  outer_radius=abs(max(rad)-ro)<=TOL,
                  segments=len(outer_angles)>=part["segments"],
                  connected=topology["components"]==1,
                  watertight=all(topology[k]==0 for k in ("boundary_edges","nonmanifold_edges",
                       "nonmanifold_vertices","winding_errors","degenerate_faces")),
                  annulus_euler=topology["vertices"]-topology["edges"]+topology["faces"]==0,
                  volume=abs(topology["volume_m3"]-expected_volume)<=.005*expected_volume,
                  normals=bad_normals==0)
    return dict(file=path.name,dimensions_m=dims,center_m=center,bore_radius_m=min(rad),
                outer_radius_m=max(rad),outer_angles=len(outer_angles),
                bad_corner_normals=bad_normals,topology=topology,checks=checks)

def main():
    profile,out=map(Path,sys.argv[sys.argv.index("--")+1:])
    report={"status":"failed","production_admitted":False,
            "blender":bpy.app.version_string,"parts":[]}
    try:
        for part in json.loads(profile.read_text())["parts"]:
            name=part["id"]
            first=inspect(out/f"{name}.glb",part)
            if not all(first["checks"].values()):
                report["parts"].append(first)
                raise RuntimeError(f"initial {name} gate failed")
            dest=out/f"{name}-roundtrip.glb"
            if bpy.ops.export_scene.gltf(filepath=str(dest),export_format="GLB")!={"FINISHED"}:
                raise RuntimeError("GLB export failed")
            second=inspect(dest,part)
            report["parts"].append({"id":name,"original":first,"roundtrip":second})
            if not all(second["checks"].values()):
                raise RuntimeError(f"roundtrip {name} gate failed")
        report["status"]="pass"
    finally:
        (out/"geometry.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")

if __name__=="__main__":
    main()
