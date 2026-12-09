# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

func _initialize() -> void:
    call_deferred("_qualify")

func _qualify() -> void:
    var scene = load("res://main.tscn").instantiate()
    root.add_child(scene)
    if not scene.ready_ok or scene.failed or scene.ticks_per_callback != 4:
        quit(1)
        return
    # physics_frame is emitted before each physics callback.
    await physics_frame
    var initial: int = scene.fixture.tick()
    var previous: int = initial
    for i in range(180):
        await physics_frame
        var now: int = scene.fixture.tick()
        if scene.failed or now != previous + 4 or scene.get_node("Sphere").position != scene.fixture.position():
            push_error("automatic native tick continuity or mirror failure")
            quit(2)
            return
        previous = now
    if previous - initial != 720 or abs(scene.fixture.position().y - 0.5) > 0.04 or scene.fixture.velocity().length() > 0.05:
        quit(3)
        return
    scene.set_physics_process(false)
    print(JSON.stringify({"scope":"godot_automatic_fixture_schedule","callbacks":180,"native_ticks":previous-initial,"tick_rate":scene.fixture.tick_rate(),"mesh_mirror_verified":true,"gameplay_verified":false}))
    scene.queue_free()
    quit(0)
