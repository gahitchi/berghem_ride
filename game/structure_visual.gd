# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Reconstruction 02 bind frames are expressed from the rear contact patch.
# All transforms are sampled from a single native snapshot.
const BIND := {
    "BR_STEERING":"yoke", "BR_FORK_UPPER":"fork", "BR_FORK_LOWER":"lower",
    "BR_FRONT_WHEEL":"front", "BR_SWINGARM":"arm", "BR_REAR_WHEEL":"rear",
    "Engine and transmission":"engine", "BR_EXHAUST":"engine", "Cooling pack":"engine",
    "Tank and body panels":"tank", "Pillion saddle":"tail",
    "Tail lamps and registration carrier":"tail", "Rear plate bracket (F54)":"tail",
    "Passenger folding peg L":"tail", "Passenger folding peg R":"tail",
    "BR_STEERING finish":"bars","Handlebar and risers (F35)":"bars", "Clutch grip L":"bars", "Twist grip R":"bars",
    "BR_LEFT_GRIP":"bars","BR_RIGHT_GRIP":"bars","Clutch lever L":"bars", "Front brake lever R":"bars", "BR_MIRRORS":"bars",
    "Swingarm pivot webs (F44)":"pivot","Final drive and chain":"arm","Countershaft sprocket":"engine"
}
const BONES := ["frame","head","pivot","tail"]
var asset: Node3D
var binds := {}
var cages := []
var shock: Node3D
var shock_bind: Transform3D

func attach(bike) -> bool:
    var doc:=GLTFDocument.new()
    var data:=GLTFState.new()
    if doc.append_from_file(ProjectSettings.globalize_path("res://../assets/moto02/ZT125-U.glb"),data)!=OK:
        return false
    asset=doc.generate_scene(data)
    if not asset:
        return false
    # Keep the existing rider, electronics and input presentation.
    for obj in bike.body.find_children("*","MeshInstance3D",true,false):
        if not obj.get_meta("rider",false):
            obj.layers=0
    for w in bike.wheels:
        w.layers=0
        for obj in w.find_children("*","MeshInstance3D",true,false):
            obj.layers=0
    bike.body.get_parent().add_child(asset)
    for key in BIND:
        var node:=asset.find_child(key,true,false) as Node3D
        if not node:
            push_error("Missing assembly pivot "+key)
            return false
        binds[node]=node.global_transform
    shock=asset.find_child("BR_REAR_SHOCK",true,false)
    shock_bind=shock.global_transform
    var display:=StandardMaterial3D.new()
    display.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
    display.albedo_texture=bike.cluster.get_parent().get_texture()
    asset.find_child("LCD glass",true,false).material_override=display
    for name in ["Tubular chassis and rear subframe finish","Frame main structure (F58) finish","Frame mounts (F58_F64_F65_F73) finish"]:
        var mesh:=asset.find_child(name,true,false) as MeshInstance3D
        if not mesh:
            return false
        skin_frame(mesh)
    return true

func skin_frame(node: MeshInstance3D):
    # Four influences per vertex. Construct once, keep source UVs,
    # normals, tangents, materials and subdivision output.
    var skeleton:=Skeleton3D.new()
    node.add_child(skeleton)
    var skin:=Skin.new()
    for i in BONES.size():
        skeleton.add_bone(BONES[i])
        skin.add_bind(i,Transform3D.IDENTITY)
    var mesh:=ArrayMesh.new()
    for i in node.mesh.get_surface_count():
        var arr:=node.mesh.surface_get_arrays(i)
        var indices:=PackedInt32Array()
        var weights:=PackedFloat32Array()
        for v in arr[Mesh.ARRAY_VERTEX]:
            var p: Vector3=node.global_transform*v
            var head:=smoothstep(.72,1.10,p.z)
            var tail:=1.-smoothstep(.22,.55,p.z)
            var pivot: float=(1.-smoothstep(.39,.69,p.y))*(1.-head-tail)
            indices.append_array([0,1,2,3])
            weights.append_array([1.-head-tail-pivot,head,pivot,tail])
        arr[Mesh.ARRAY_BONES]=indices
        arr[Mesh.ARRAY_WEIGHTS]=weights
        mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arr)
        mesh.surface_set_material(i,node.mesh.surface_get_material(i))
    node.mesh=mesh
    node.skeleton=node.get_path_to(skeleton)
    node.skin=skin
    cages.append([skeleton,node.global_transform])

func pose(state: Dictionary):
    var members: Dictionary=state.structure
    var motion: Dictionary={}
    for key in members:
        var m: Dictionary=members[key]
        var b:=Basis(m.rotation as Quaternion)
        if m.has("phase"):
            b=b*Basis(Vector3.RIGHT,m.phase)
        motion[key]=Transform3D(b,m.position-b*m.rest)
    asset.global_transform=motion.frame
    for node in binds:
        var part: String=BIND[String(node.name)]
        var mapped: Transform3D=motion[part]*binds[node]
        # Align the exported pivot to the physical centre even when
        # nominal unloaded radii differ from the artist's tyre section.
        if members[part].has("phase"):
            mapped.origin=members[part].position
        node.global_transform=mapped
    for cage in cages:
        var skeleton: Skeleton3D=cage[0]
        var rest: Transform3D=cage[1]
        for i in BONES.size():
            var key: String=BONES[i]
            var delta:=Transform3D.IDENTITY
            # A severed end must not stretch a welded tube across islands.
            if members[key].connected:
                delta=rest.affine_inverse()*asset.global_transform.affine_inverse()*motion[key]*rest
            skeleton.set_bone_pose(i,delta)
    var top:=Vector3(0,.664,.49)
    var foot:=Vector3(0,.371,.368)
    var axis:=foot-top
    var upper: Vector3=asset.global_transform.affine_inverse()*(motion.eye*top)
    var moved: Vector3=asset.global_transform.affine_inverse()*(motion.arm*foot)-upper
    var scale_axis:=Basis(Quaternion(Vector3.UP,axis.normalized()))
    var stretch:=scale_axis*Basis.from_scale(Vector3(1,moved.length()/axis.length(),1))*scale_axis.inverse()
    shock.transform=Transform3D(Basis(Quaternion(axis.normalized(),moved.normalized()))*stretch*shock_bind.basis,upper)
    asset.find_child("Final drive and chain",true,false).visible=state.chain
    for i in 2:
        var key: String=["front","rear"][i]
        var axle: Node3D=asset.find_child(["BR_FRONT_WHEEL","BR_REAR_WHEEL"][i],true,false)
        if axle.global_position.distance_to(members[key].position)>.003:
            push_error("Wheel registration exceeded 3 mm")
