# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Generic visual-only surface palette; no exact material or physics claim.
const SurfaceShader=preload("res://br01_surface.gdshader")
const PALETTE={"paved":Color(.23,.24,.25),"unpaved":Color(.38,.33,.26),"unknown":Color(.29,.29,.29)}
const DIAGNOSTIC={"paved":Color(.24,.56,.45),"unpaved":Color(.65,.39,.17),"unknown":Color(.52,.46,.60)}
var normal_material: ShaderMaterial
var debug_material: StandardMaterial3D
var normal_mesh: ArrayMesh
var debug_mesh: ArrayMesh
var classification_counts: Dictionary={}

static func surface(tint: Color,grain: float,macro: float,strength: float) -> ShaderMaterial:
    var mat:=ShaderMaterial.new()
    mat.shader=SurfaceShader
    mat.set_shader_parameter("base_color",tint)
    mat.set_shader_parameter("grain_per_m",grain)
    mat.set_shader_parameter("macro_per_m",macro)
    mat.set_shader_parameter("grain_strength",strength)
    return mat

# Shared presentation for both permanent and streamed scenery. This is an
# approximate architectural palette, never source material classification.
static func scenery(layer: String,tint: Color,architecture: bool=false) -> ShaderMaterial:
    var grain:=24.0 if layer=="terrain" else 45.0
    var macro:=.24 if layer=="terrain" else .5
    var mat:=surface(tint,grain,macro,.09)
    mat.set_shader_parameter("architecture_mode",0)
    if architecture and layer=="buildings":
        mat.set_shader_parameter("architecture_mode",1)
        mat.set_shader_parameter("roof_color",Color(.53,.29,.19))
        mat.set_shader_parameter("underside_color",Color(.43,.40,.36))
    elif architecture and layer in ["walls","retaining"]:
        mat.set_shader_parameter("architecture_mode",2)
    return mat

# Preserve the exact native indexed geometry. Color alpha is a discrete
# per-shell visual selector, never output transparency or physical material.
static func building_palette(mesh: ArrayMesh,row: Dictionary,tint: Color) -> ArrayMesh:
    if mesh==null or mesh.get_surface_count()!=1:
        return null
    var arrays:=mesh.surface_get_arrays(0)
    var vertices: PackedVector3Array=arrays[Mesh.ARRAY_VERTEX]
    var indices: PackedInt32Array=arrays[Mesh.ARRAY_INDEX]
    var features: Variant=row.get("features")
    if not features is Array or features.is_empty() or features.size()>4096 or vertices.is_empty() or indices.is_empty() or indices.size()%3!=0:
        return null
    if row.get("vertex_count")!=vertices.size() or row.get("triangle_count")!=indices.size()/3:
        return null
    var colors:=PackedColorArray()
    colors.resize(vertices.size())
    var next_vertex:=0
    var next_triangle:=0
    for f in features:
        if not f is Dictionary:
            return null
        var span: Array=[f.get("vertex_start"),f.get("vertex_count"),f.get("triangle_start"),f.get("triangle_count")]
        for n in span:
            if not (n is int or n is float) or not is_finite(float(n)) or floor(float(n))!=float(n) or n<0 or n>131072:
                return null
        var nv:=int(span[1])
        var nt:=int(span[3])
        if int(span[0])!=next_vertex or int(span[2])!=next_triangle or nv<1 or nt<1 or next_vertex+nv>vertices.size() or (next_triangle+nt)*3>indices.size():
            return null
        for i in range(next_triangle*3,(next_triangle+nt)*3):
            if indices[i]<next_vertex or indices[i]>=next_vertex+nv:
                return null
        var color:=tint
        color.a=1.0
        if f.has("appearance_candidate"):
            if f.get("appearance_candidate")!="torre_adalberto_stone_candidate" or f.get("feature_id")!=26619 or f.get("source_geometry_wkb_sha256")!="fee1a3a844f099defd2d19ada02939f131dc4dfdcb79c91a322e04c16005108c" or f.get("source_type")!="01" or f.get("extrusion_type")!="02" or f.get("landmark_identity_confirmed")!=false:
                return null
            color=Color(.57,.52,.43,.25)
        for i in range(next_vertex,next_vertex+nv):
            colors[i]=color
        next_vertex+=nv
        next_triangle+=nt
    if next_vertex!=vertices.size() or next_triangle*3!=indices.size():
        return null
    arrays[Mesh.ARRAY_COLOR]=colors
    var out:=ArrayMesh.new()
    out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arrays)
    return out

func configure(mesh: ArrayMesh,manifest: Dictionary) -> bool:
    if mesh==null or mesh.get_surface_count()!=1:
        return false
    var arrays:=mesh.surface_get_arrays(0)
    var vertices: PackedVector3Array=arrays[Mesh.ARRAY_VERTEX]
    var indices: PackedInt32Array=arrays[Mesh.ARRAY_INDEX]
    if vertices.is_empty() or indices.is_empty() or indices.size()%3!=0:
        return false
    var colors:=PackedColorArray()
    var debug_colors:=PackedColorArray()
    colors.resize(vertices.size())
    debug_colors.resize(vertices.size())
    colors.fill(PALETTE["unknown"])
    debug_colors.fill(DIAGNOSTIC["unknown"])
    var rows: Variant=manifest.get("parts",[])
    if not rows is Array or rows.is_empty() or rows.size()>2048:
        return false
    var next_vertex:=0
    var next_triangle:=0
    var counts: Dictionary={"paved":0,"unpaved":0,"unknown":0}
    for row in rows:
        if not row is Dictionary:
            return false
        var span: Array=[row.get("vertex_start"),row.get("vertex_count"),row.get("triangle_start"),row.get("triangle_count")]
        for n in span:
            if not (n is int or n is float) or not is_finite(float(n)) or float(n)!=floor(float(n)) or n<0 or n>131072:
                return false
        var nv:=int(span[1])
        var nt:=int(span[3])
        if int(span[0])!=next_vertex or int(span[2])!=next_triangle or nv<1 or nt<1:
            return false
        if next_vertex+nv>vertices.size() or (next_triangle+nt)*3>indices.size():
            return false
        var evidence: Variant=row.get("surface_evidence",{})
        var kind: String="unknown"
        if evidence is Dictionary:
            var candidate: String=str(evidence.get("visual_class_candidate","unknown"))
            if PALETTE.has(candidate):
                kind=candidate
        for i in range(next_triangle*3,(next_triangle+nt)*3):
            if indices[i]<next_vertex or indices[i]>=next_vertex+nv:
                return false
        for i in range(next_vertex,next_vertex+nv):
            colors[i]=PALETTE[kind]
            debug_colors[i]=DIAGNOSTIC[kind]
        counts[kind]+=nt
        next_vertex+=nv
        next_triangle+=nt
    if next_vertex!=vertices.size() or next_triangle*3!=indices.size():
        return false
    classification_counts=counts
    normal_mesh=ArrayMesh.new()
    debug_mesh=ArrayMesh.new()
    arrays[Mesh.ARRAY_COLOR]=colors
    normal_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arrays)
    arrays[Mesh.ARRAY_COLOR]=debug_colors
    debug_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arrays)
    normal_material=surface(Color.WHITE,85.0,.65,.11)
    normal_material.set_shader_parameter("vertex_palette",true)
    debug_material=StandardMaterial3D.new()
    debug_material.vertex_color_use_as_albedo=true
    debug_material.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
    return true

func apply(instance: MeshInstance3D,diagnostic: bool) -> void:
    if diagnostic:
        instance.mesh=debug_mesh
        instance.material_override=debug_material
    else:
        instance.mesh=normal_mesh
        instance.material_override=normal_material
