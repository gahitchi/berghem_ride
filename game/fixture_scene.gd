# SPDX-License-Identifier: GPL-3.0-only
extends Node3D

# Godot presents the native world; it has no independent rigid bodies.
var automatic_ticks: bool = true
var fixture: RefCounted
var ready_ok: bool = false
var failed: bool = false
var ticks_per_callback: int = 0

func _ready() -> void:
    if not ClassDB.class_exists("BRPhysicsFixture"):
        _fail("native fixture unavailable")
        return
    fixture = ClassDB.instantiate("BRPhysicsFixture")
    if fixture == null:
        _fail("native fixture instantiation failed")
        return
    var rate: int = fixture.tick_rate()
    var engine_rate: int = Engine.physics_ticks_per_second
    if engine_rate <= 0 or rate % engine_rate != 0:
        _fail("non-integral native tick schedule")
        return
    ticks_per_callback = int(rate / engine_rate)
    if ticks_per_callback < 1:
        _fail("invalid native tick schedule")
        return
    var floor_mesh := BoxMesh.new()
    floor_mesh.size = fixture.floor_size()
    $Floor.mesh = floor_mesh
    $Floor.position = fixture.floor_center()
    var sphere_mesh := SphereMesh.new()
    sphere_mesh.radius = fixture.sphere_radius()
    sphere_mesh.height = 2.0 * sphere_mesh.radius
    $Sphere.mesh = sphere_mesh
    ready_ok = true
    _mirror()
    set_physics_process(automatic_ticks)

func _fail(message: String) -> void:
    failed = true
    ready_ok = false
    set_physics_process(false)
    push_error(message)
    $HUD/Status.text = "C01 qualification failure: " + message

func _mirror() -> void:
    $Sphere.position = fixture.position()
    $HUD/Status.text = "BergamoRide | Native Jolt test fixture\nTick %d | Height %.4f m\nSynthetic collision test — not gameplay" % [fixture.tick(), fixture.position().y]

func advance_fixture(count: int) -> bool:
    if not ready_ok or failed or count < 0 or count > 2400:
        return false
    var expected: int = fixture.tick() + count
    if not fixture.step_ticks(count) or fixture.tick() != expected:
        _fail("native step or tick continuity failure")
        return false
    _mirror()
    return true

func _physics_process(_delta: float) -> void:
    advance_fixture(ticks_per_callback)
