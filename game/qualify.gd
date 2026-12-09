# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
func _initialize():
    if not ClassDB.class_exists("BRPhysicsFixture"):
        push_error("native fixture unavailable")
        quit(1)
        return
    var fixture = ClassDB.instantiate("BRPhysicsFixture")
    if fixture == null or fixture.tick() != 0 or abs(fixture.position().y - 2.0) > 0.001:
        quit(2)
        return
    if fixture.step_ticks(-1) or fixture.tick() != 0:
        quit(3)
        return
    if not fixture.step_ticks(60) or fixture.tick() != 60 or abs(fixture.position().y - 1.6934375) > 0.03:
        quit(4)
        return
    if not fixture.step_ticks(660) or fixture.tick() != 720 or abs(fixture.position().y - 0.5) > 0.04:
        quit(5)
        return
    print(JSON.stringify({"scope":"godot_native_synthetic_fixture","ticks":fixture.tick(),"rest_y":fixture.position().y,"gameplay_verified":false}))
    quit(0)
