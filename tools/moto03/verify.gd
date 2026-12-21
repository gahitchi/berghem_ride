# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

var directory := OS.get_environment("OUT") + "/"
var report := {}
var errors := []

func _initialize():
    start.call_deferred()

func check(ok: bool, message: String):
    if not ok:
        errors.append(message)
        push_error(message)

func basis_change(v: Array) -> Vector3:
    return Vector3(v[0], v[2], -v[1])

func start():
    var manifest = JSON.parse_string(FileAccess.get_file_as_string(directory + "components.json"))
    var parts: Dictionary = manifest.components
    for level in [2,1]:
        var file := "rig%d.glb" % level
        check(FileAccess.get_sha256(directory + file) == manifest.sha256[file], "hash")
        var gltf := GLTFDocument.new()
        var state := GLTFState.new()
        if gltf.append_from_file(directory + file, state) != OK:
            quit(2)
            return
        var model := gltf.generate_scene(state)
        root.add_child(model)
        var nodes := {}
        var triangles := 0
        var collision_faces := 0
        for key in parts:
            var obj: Node3D = model if model.name == key else model.find_child(key,true,false)
            if not obj:
                push_error("Missing "+key)
                quit(3)
                return
            nodes[key] = obj
            var item: Dictionary = parts[key]
            if item.parent:
                check(obj.get_parent().name == item.parent,key+" parent")
            check(obj.position.distance_to(basis_change(item.translation_mm)*.001)<.000001,key+" origin")
            check(obj.basis.is_equal_approx(Basis.IDENTITY),key+" axes")
            if obj is MeshInstance3D:
                var mesh: Mesh = obj.mesh
                triangles += mesh.surface_get_array_index_len(0)/3
                if key == "Bracket":
                    check(mesh.get_aabb().size.distance_to(Vector3(.100,.008,.048))<.000001,"dimensions")
                if item.has("collision"):
                    var body := StaticBody3D.new()
                    var shape := CollisionShape3D.new()
                    shape.shape = mesh.create_trimesh_shape()
                    collision_faces += shape.shape.get_faces().size()/3
                    if level==1:
                        var path: String = directory+key+".collision.res"
                        check(ResourceSaver.save(shape.shape,path)==OK,"save "+key)
                        var saved := ResourceLoader.load(path) as ConcavePolygonShape3D
                        check(saved.get_faces().size()==shape.shape.get_faces().size(),"reload "+key)
                    body.add_child(shape)
                    obj.add_child(body)
        # Test-only local deflection, in the same frame and region as the child decal.
        var moved := 0
        for key in [parts.Panel.damage.region,parts.Panel.damage.retain[0]]:
            var source: Mesh = nodes[key].mesh
            var data := source.surface_get_arrays(0)
            var positions: PackedVector3Array = data[Mesh.ARRAY_VERTEX]
            for i in positions.size():
                var p := positions[i]
                var influence := maxf(0.0,1.0-Vector2(p.x-.013,p.z).length()/.018)
                if influence>0:
                    positions[i].y -= .002*influence*influence
                    moved += 1
            data[Mesh.ARRAY_VERTEX] = positions
            var region := ArrayMesh.new()
            region.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,data)
            check(region.surface_get_array_index_len(0)==source.surface_get_array_index_len(0),"region connectivity")
            if level==1:
                check(ResourceSaver.save(region,directory+key+".damage.res")==OK,"damage geometry")
        check(moved>0,"deformation samples")
        var material: StandardMaterial3D = nodes.Panel.mesh.surface_get_material(0)
        for texture in [material.albedo_texture, material.normal_texture, material.roughness_texture, material.metallic_texture]:
            check(texture != null and texture.get_width()==256 and texture.get_height()==256, "PBR texture")
        await physics_frame
        await physics_frame
        var space: PhysicsDirectSpaceState3D = nodes.Bracket.get_world_3d().direct_space_state
        var hit := space.intersect_ray(PhysicsRayQueryParameters3D.create(Vector3(0,.05,.01),Vector3(0,-.01,.01)))
        check(not hit.is_empty() and abs(hit.position.y-.008)<.00001,"plate hit")
        var hole := space.intersect_ray(PhysicsRayQueryParameters3D.create(Vector3(.034,.009,0),Vector3(.034,-.01,0)))
        check(hole.is_empty(),"bore must remain open")
        var swivel: Node3D = nodes.Swivel
        var tip: Node3D = nodes.Outlet
        var axis := basis_change(parts.Swivel.axis)
        var offset := tip.global_position-swivel.global_position
        var worst := 0.0
        var fixed: Vector3 = nodes.Fastener.global_position
        for angle in [-20.,-10.,0.,10.,20.,0.]:
            swivel.basis = Basis(axis,deg_to_rad(angle))
            var expected := swivel.global_position+offset.rotated(Vector3.UP,deg_to_rad(angle))
            worst = maxf(worst,tip.global_position.distance_to(expected)*1000)
            check(nodes.Fastener.global_position.is_equal_approx(fixed),"fixed anchor")
        check(worst<.001,"pivot residual")
        var detach: Node3D = nodes[parts.Tube.damage.region]
        var rest := detach.global_transform
        detach.reparent(model,true)
        check(detach.global_transform.is_equal_approx(rest) and tip.get_parent()==detach,"damage separation")
        report[file] = {"deflected_vertices":moved,"nodes":nodes.size(),"triangles":triangles,"collision_triangles":collision_faces,
                         "pivot_max_mm":worst,"texture_slots":4,"plate_hit_mm":hit.position.y*1000,
                         "bore_clear":hole.is_empty(),"detached":detach.get_parent()==model}
        root.remove_child(model)
        model.free()
    print(JSON.stringify(report))
    if not errors.is_empty():
        quit(4)
        return
    FileAccess.open(directory+"godot.json",FileAccess.WRITE).store_string(JSON.stringify(report,"  "))
    quit(0)
