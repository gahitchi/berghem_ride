# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Native wheel, tyre material and supporting road in the normal viewer.
const Viewer = preload("res://jolt_bike_viewer.tscn")

func _initialize() -> void:
    call_deferred("_capture")

func _capture() -> void:
    var scene = Viewer.instantiate()
    root.add_child(scene)
    scene.process_mode = Node.PROCESS_MODE_DISABLED
    if scene.failed or not scene.state.get("physics03",false):
        quit(1)
        return
    scene.label.get_parent().hide()
    scene.ride_audio.suspend()
    var folder:=OS.get_environment("CAPTURE_DIR")
    print("TYRE_GPU ",RenderingServer.get_video_adapter_name())
    if not scene.world.step_ticks(0,240,0.,0.,.5,.4,0,0.,true,true,false,false,0,3):
        quit(1)
        return
    scene.state=scene.world.snapshot()
    scene._mirror()
    var wheel: Dictionary=scene.state["wheels"][0]
    var tyre: Dictionary=wheel["tyre"]
    var material: Material=scene.bike_visual.tyre_nodes[0].material_override
    if not wheel["contact"] or not material is ShaderMaterial or tyre["deflection_m"]<=0.0:
        quit(1)
        return
    var centre: Vector3=wheel["position"]
    var target: Vector3=centre.lerp(tyre["point"],.78)
    var axis: Vector3=scene.wheels[0].global_basis.y
    scene.camera.position=target+axis*.65+Vector3.UP*.025
    scene.camera.look_at(target,Vector3.UP)
    scene.camera.fov=22.
    scene.camera.near=.025
    print("TYRE_SUPPORT ",tyre," ",material.get_shader_parameter("support"))
    for i in range(10):
        await RenderingServer.frame_post_draw
    var err:=root.get_texture().get_image().save_png(folder+"/front-loaded.png")
    scene.free()
    quit(0 if err==OK else 1)
