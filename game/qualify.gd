# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

func _initialize() -> void:
    call_deferred("_qualify")

func _qualify() -> void:
    var scene = load("res://main.tscn").instantiate()
    scene.automatic_ticks = false
    root.add_child(scene)
    if not scene.ready_ok or scene.failed:
        quit(1)
        return
    var fixture = scene.fixture
    if fixture.tick() != 0 or abs(fixture.position().y - 2.0) > 0.001:
        quit(2)
        return
    if scene.advance_fixture(-1) or fixture.tick() != 0 or scene.ticks_per_callback != 4:
        quit(3)
        return
    var floor_mesh = scene.get_node("Floor").mesh
    var sphere_mesh = scene.get_node("Sphere").mesh
    if floor_mesh.size != fixture.floor_size() or scene.get_node("Floor").position != fixture.floor_center() or abs(sphere_mesh.radius - fixture.sphere_radius()) > 0.000001:
        quit(4)
        return
    var samples: Array = []
    for tick in [0, 1, 60, 120, 240, 480, 720]:
        if not scene.advance_fixture(tick - fixture.tick()) or fixture.tick() != tick:
            quit(5)
            return
        var p: Vector3 = fixture.position()
        var v: Vector3 = fixture.velocity()
        if not p.is_finite() or not v.is_finite() or scene.get_node("Sphere").position != p:
            quit(6)
            return
        if tick == 60 and abs(p.y - 1.6934375) > 0.03:
            quit(7)
            return
        if tick == 720 and (abs(p.y - 0.5) > 0.04 or v.length() > 0.05):
            quit(8)
            return
        samples.append({"tick": tick, "position": [p.x,p.y,p.z], "velocity": [v.x,v.y,v.z]})
    print(JSON.stringify({"scope":"godot_fixture_trace","hz":fixture.tick_rate(),"samples":samples,"mesh_mirror_verified":true,"gameplay_verified":false}))
    scene.free()
    quit(0)
