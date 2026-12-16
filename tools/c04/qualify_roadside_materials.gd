# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
## Inspect the GLTFDocument path used by the game before graphics qualification.

func _initialize() -> void:
    var args := OS.get_cmdline_user_args()
    if args.size() != 1:
        push_error("Provide one C04 roadside candidate path")
        quit(1)
        return
    var folder := args[0]
    var report = JSON.parse_string(FileAccess.get_file_as_string(folder.path_join("roadside-pass.json")))
    if not report is Dictionary:
        push_error("Roadside receipt could not be read")
        quit(1)
        return
    var files := {"san-vigilio-castle.glb": true}
    var required := ["cobbles", "slab", "soil", "masonry", "kerbstone", "setts"]
    for receipt in ["roadside-pass.json", "corridor-roadside-pass.json", "branch-roadside-pass.json"]:
        var path := folder.path_join(receipt)
        if not FileAccess.file_exists(path):
            continue
        var item = JSON.parse_string(FileAccess.get_file_as_string(path))
        for part in item["ground_visuals"]:
            files[str(part).path_join("street-material-preview.glb")] = true
        for scene in item.get("scenery_files", []):
            files[str(scene)] = true
        if receipt == "corridor-roadside-pass.json":
            required.append("asphalt")
    var names := {}
    var textured_triangles := 0
    var started_usec := Time.get_ticks_usec()
    for path in files:
        var bytes := FileAccess.get_file_as_bytes(folder.path_join(path))
        var state := GLTFState.new()
        var doc := GLTFDocument.new()
        if doc.append_from_buffer(bytes, "", state) != OK:
            push_error("Could not import " + path)
            quit(1)
            return
        var model := doc.generate_scene(state)
        if model == null:
            push_error("Could not create " + path)
            quit(1)
            return
        for instance: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
            var mesh := instance.mesh
            for index in range(mesh.get_surface_count()):
                var mat := mesh.surface_get_material(index) as BaseMaterial3D
                if mat == null or not mat.resource_name in required:
                    continue
                var arrays := mesh.surface_get_arrays(index)
                var tangents: Variant = arrays[Mesh.ARRAY_TANGENT]
                if mat.albedo_texture == null or mat.normal_texture == null or tangents == null or tangents.is_empty():
                    push_error("Missing mapped material data: " + mat.resource_name)
                    model.free()
                    quit(1)
                    return
                var packed_material := mat as ORMMaterial3D
                var standard_material := mat as StandardMaterial3D
                var has_orm := packed_material != null and packed_material.orm_texture != null
                var has_separate := standard_material != null and standard_material.roughness_texture != null and standard_material.ao_texture != null
                if not has_orm and not has_separate:
                    push_error("Missing roughness or occlusion: " + mat.resource_name)
                    model.free()
                    quit(1)
                    return
                var px := int(mat.albedo_texture.get_size().x)
                if not names.has(mat.resource_name):
                    names[mat.resource_name] = []
                if not px in names[mat.resource_name]:
                    names[mat.resource_name].append(px)
                    names[mat.resource_name].sort()
                textured_triangles += arrays[Mesh.ARRAY_INDEX].size() / 3
        model.free()
    if names.size() != required.size():
        push_error("Missing surfaces in the loaded candidate: " + str(names))
        quit(1)
        return
    print(JSON.stringify({
        "glb_files": files.keys(),
        "material_resolution_px": names,
        "textured_triangles": textured_triangles,
        "headless_import_and_inspection_ms": (Time.get_ticks_usec() - started_usec) / 1000.0,
    }))
    quit()
