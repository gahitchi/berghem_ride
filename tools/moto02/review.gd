# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Standalone presentation. Godot +Z is forward, +X left, +Y up.
var bike: Node3D
var camera: Camera3D
var clock := 0.0
var animate := false
var focus := Vector3(0,.61,.67)
var yaw := -.87
var elevation := .22
var distance := 3.65
var rest := {}
var lcd
var label: Label

func _initialize():
    start.call_deferred()

func part(key: String) -> Node3D:
    return bike.find_child(key,true,false) as Node3D

func start():
    var gltf := GLTFDocument.new()
    var state := GLTFState.new()
    var path := ProjectSettings.globalize_path("res://../assets/moto02/ZT125-U.glb")
    if gltf.append_from_file(path,state) != OK:
        push_error("Could not read "+path)
        quit(1)
        return
    bike = gltf.generate_scene(state)
    root.add_child(bike)
    var meshes := bike.find_children("*","MeshInstance3D",true,false)
    var bounds := AABB()
    var triangles := 0
    for m in meshes:
        var box: AABB = m.global_transform * m.get_aabb()
        bounds = bounds.merge(box)
        for i in m.mesh.get_surface_count():
            triangles += m.mesh.surface_get_array_index_len(i)/3
    for key in ["BR_STEERING","BR_FORK_LOWER","BR_SWINGARM","BR_FRONT_WHEEL","BR_REAR_WHEEL","Twist grip R","Clutch lever L","Front brake lever R","LCD glass"]:
        if not part(key):
            push_error("Missing "+key)
            quit(2)
            return
        rest[key]=part(key).transform
    var front := part("BR_FRONT_WHEEL")
    var rear := part("BR_REAR_WHEEL")
    var span := front.global_position.z-rear.global_position.z
    print("Runtime mesh count ",meshes.size()," triangles ",triangles," wheelbase ",span," bounds ",bounds)
    if absf(span-1.355)>.0001 or triangles<500000 or absf(bounds.size.z-1.992)>.02 or absf(bounds.size.x-.845)>.03:
        quit(3)
        return
    var home := front.global_position
    var swing := part("BR_SWINGARM").global_position
    var stem := part("BR_STEERING").global_position
    var axle := front.global_basis.y
    var rear_home := rear.global_position
    var axis := (part("BR_STEER_TOP").global_position-stem).normalized()
    for amount in [.8,-.8,0.]:
        pose(amount)
        var rotation := Basis(axis,amount*.37)
        var expected := stem+rotation*(home-stem)+axis*.04*absf(amount)
        var rear_expected := swing+Basis(Vector3.RIGHT,absf(amount)*.082)*(rear_home-swing)
        var error := maxf(front.global_position.distance_to(expected),rear.global_position.distance_to(rear_expected))
        print("Pose ",amount," axle residual mm ",error*1000)
        if error>.0001 or front.global_basis.y.distance_to(rotation*axle)>.0001 or rear.global_basis.y.distance_to(Vector3.RIGHT)>.0001:
            push_error("Unexpected steering or suspension motion")
            quit(4)
            return
    if DisplayServer.get_name()=="headless" and not "--exercise-viewer" in OS.get_cmdline_user_args():
        print("Pivot smoke passed")
        quit(0)
        return
    camera=Camera3D.new()
    label=Label.new()
    root.add_child(camera)
    camera.near=.015
    camera.current=true
    var world := WorldEnvironment.new()
    var env := Environment.new()
    world.environment=env
    env.background_mode=Environment.BG_SKY
    env.sky=Sky.new()
    env.sky.sky_material=ProceduralSkyMaterial.new()
    env.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color=Color(.89,.92,.99)
    env.ambient_light_energy=.62
    env.tonemap_mode=Environment.TONE_MAPPER_ACES
    root.add_child(world)
    for position in [Vector3(-3,4,3),Vector3(2,1,-2)]:
        var light := DirectionalLight3D.new()
        light.light_energy=2.1 if position.y>2 else .8
        light.shadow_enabled=position.y>2
        root.add_child(light)
        light.position=position
        light.look_at(Vector3.ZERO)
    var floor_mesh := MeshInstance3D.new()
    var plane := PlaneMesh.new()
    plane.size=Vector2(80,80)
    floor_mesh.mesh=plane
    var paint := StandardMaterial3D.new()
    paint.albedo_color=Color(.45,.49,.53)
    floor_mesh.material_override=paint
    root.add_child(floor_mesh)
    var screen := SubViewport.new()
    screen.size=Vector2i(1280,800)
    screen.render_target_update_mode=SubViewport.UPDATE_ALWAYS
    root.add_child(screen)
    lcd=preload("res://zontes_lcd.gd").new()
    screen.add_child(lcd)
    lcd.size=Vector2(640,400)
    lcd.scale=Vector2(2,2)
    lcd.set_electrical_state(true,false,false,false)
    lcd.trip_mode=true
    var face := StandardMaterial3D.new()
    face.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
    face.albedo_texture=screen.get_texture()
    face.cull_mode=BaseMaterial3D.CULL_DISABLED
    (part("LCD glass") as MeshInstance3D).material_override=face
    root.add_child(label)
    label.position=Vector2(20,18)
    label.add_theme_color_override("font_shadow_color",Color.BLACK)
    label.text="ZT125-U    /    1–5 views     Drag to orbit     Wheel to zoom     Space to articulate     H to hide"
    orbit()

func pose(amount: float):
    for key in rest:
        part(key).transform=rest[key]
    part("BR_STEERING").rotate_object_local(Vector3.UP,amount*.37)
    part("BR_FORK_LOWER").translate_object_local(Vector3.UP*.04*absf(amount))
    part("BR_SWINGARM").rotate_object_local(Vector3.UP,absf(amount)*.082)
    for key in ["BR_FRONT_WHEEL","BR_REAR_WHEEL"]:
        part(key).rotate_object_local(Vector3.UP,amount*3)
    part("Twist grip R").rotate_object_local(Vector3.UP,amount*.45)

func _process(delta):
    if lcd:
        if animate:
            clock+=delta
            pose(sin(clock))
        lcd.update_state({"velocity":Vector3(0,0,12 if animate else 0),"rpm":6000 if animate else 1500,
            "gear":3 if animate else 0,"valid":true,"tick":roundi(clock*240),
            "thermal_candidate":{"fuel_bars":6,"coolant_bars":3}},12500)
        lcd.advance_presentation(delta)
    return false

func orbit():
    camera.fov=27
    camera.position=focus+distance*Vector3(sin(yaw)*cos(elevation),sin(elevation),cos(yaw)*cos(elevation))
    camera.look_at(focus)

func _input(event):
    if not lcd:return
    if event is InputEventMouseMotion and event.button_mask & MOUSE_BUTTON_MASK_LEFT:
        yaw-=event.relative.x*.008
        elevation=clampf(elevation+event.relative.y*.008,-.15,1.52)
        orbit()
    if event is InputEventMouseButton and event.pressed and event.button_index in [4,5]:
        distance=clampf(distance*(.89 if event.button_index==4 else 1.12),.45,7)
        orbit()
    if event is InputEventKey and event.pressed and not event.echo:
        match event.keycode:
            KEY_ESCAPE:quit()
            KEY_H:label.visible=not label.visible
            KEY_SPACE:
                animate=not animate
                if not animate:pose(0)
            KEY_1,KEY_2,KEY_3,KEY_4:
                yaw=[-.87,-PI/2,0.,PI][event.keycode-KEY_1]
                elevation=.22 if event.keycode==KEY_1 else .045
                distance=3.65
                orbit()
            KEY_5:
                camera.position=Vector3(0,1.522,.366)
                camera.fov=36
                camera.look_at(Vector3(0,1.033,1.02))
