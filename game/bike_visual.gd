# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
## Procedural presentation-only motorcycle and rider. No collision shapes,
## force application, imported third-party assets or calibration changes.
## Chassis local +Z forward, +X left, +Y up; wheel local +Y axle.
const Cluster = preload("res://zontes_lcd.gd")
const BrakeAssets = preload("res://zontes_brake_assets.gd")
const TyreMesh = preload("res://zontes_tyre_mesh.gd")
const RimMesh = preload("res://zontes_rim_mesh.gd")
const WheelDetails = preload("res://zontes_wheel_details.gd")
var detail
var body: MeshInstance3D
var cluster: Control
var helmet: MeshInstance3D
var helmet_visor: MeshInstance3D
var wheels: Array[MeshInstance3D]
var tyre_nodes: Array[MeshInstance3D]=[]
var steering: Node3D
var torso: MeshInstance3D
var forks: Array[MeshInstance3D]=[]
var sliders: Array[MeshInstance3D]=[]
var swingarms: Array[MeshInstance3D]=[]
var upper_arms: Array[MeshInstance3D]=[]
var forearms: Array[MeshInstance3D]=[]
var thighs: Array[MeshInstance3D]=[]
var shins: Array[MeshInstance3D]=[]
var hands: Array[MeshInstance3D]=[]
var boots: Array[MeshInstance3D]=[]
var orange: StandardMaterial3D
var blue: StandardMaterial3D
var black: StandardMaterial3D
var rubber: StandardMaterial3D
var metal: StandardMaterial3D
var fabric: StandardMaterial3D
var visor: StandardMaterial3D
var headlamp: StandardMaterial3D
var tail: StandardMaterial3D
var indicators: Array[MeshInstance3D]=[]
var indicator_off: StandardMaterial3D
var indicator_on: StandardMaterial3D
var head_off: StandardMaterial3D
var head_high: StandardMaterial3D
var tail_off: StandardMaterial3D
var tail_brake: StandardMaterial3D
var head_face: MeshInstance3D
var tail_face: MeshInstance3D

func _mat(c: Color, roughness: float=.65, metallic: float=0.0, glow: bool=false) -> StandardMaterial3D:
    var m:=StandardMaterial3D.new()
    m.albedo_color=c
    m.roughness=roughness
    m.metallic=metallic
    if glow:
        m.emission_enabled=true
        m.emission=c
        m.emission_energy_multiplier=.45
    return m

func _instance(parent: Node3D, mesh: Mesh, m: Material, p: Vector3=Vector3.ZERO) -> MeshInstance3D:
    var node:=MeshInstance3D.new()
    node.mesh=mesh
    node.material_override=m
    parent.add_child(node)
    node.position=p
    return node

func _box(parent: Node3D,p: Vector3,size: Vector3,m: Material) -> MeshInstance3D:
    var mesh:=BoxMesh.new()
    mesh.size=size
    return _instance(parent,mesh,m,p)

func _oval(parent: Node3D,p: Vector3,size: Vector3,m: Material) -> MeshInstance3D:
    var mesh:=SphereMesh.new()
    mesh.radius=.5
    mesh.height=1.0
    mesh.radial_segments=24
    mesh.rings=12
    var node:=_instance(parent,mesh,m,p)
    node.scale=size
    return node

func _cylinder(parent: Node3D,p: Vector3,r: float,h: float,m: Material) -> MeshInstance3D:
    var mesh:=CylinderMesh.new()
    mesh.top_radius=r
    mesh.bottom_radius=r
    mesh.height=h
    mesh.radial_segments=20
    mesh.rings=1
    return _instance(parent,mesh,m,p)

func _link(parent: Node3D,r: float,m: Material) -> MeshInstance3D:
    return _cylinder(parent,Vector3.ZERO,r,1.0,m)

func _place_link(node: MeshInstance3D,a: Vector3,b: Vector3) -> void:
    var d:=b-a
    var length:=d.length()
    node.visible=length>.0001
    if not node.visible:
        return
    node.position=(a+b)*.5
    node.quaternion=Quaternion(Vector3.UP,d/length)
    node.scale=Vector3(1,length,1)

func _fixed_link(parent: Node3D,a: Vector3,b: Vector3,r: float,m: Material) -> void:
    _place_link(_link(parent,r,m),a,b)

func _torus(parent: Node3D,inner: float,outer: float,width: float,m: Material) -> MeshInstance3D:
    var mesh:=TorusMesh.new()
    mesh.inner_radius=inner
    mesh.outer_radius=outer
    mesh.rings=36
    mesh.ring_segments=12
    var node:=_instance(parent,mesh,m)
    node.scale.y=width/(outer-inner)
    return node

func _wheel(root: MeshInstance3D,front: bool,model_radius: float,model_width: float,disc: Node3D=null,zontes_candidate: bool=false) -> void:
    root.mesh=null
    # Remove the old diagnostic spin marker, leaving the pose root intact.
    for child in root.get_children():
        root.remove_child(child)
        child.queue_free()
    # Use the same nominal tyre envelope as the selected native physics mode.
    if zontes_candidate:
        var bead_width:=TyreMesh.bead_width(front)
        tyre_nodes.append(_instance(root,TyreMesh.make(model_radius,model_width,bead_width),rubber))
        # Candidate cross-section, with bead seats at documented dimensions.
        var rim:=_instance(root,RimMesh.make(bead_width),black)
        rim.name="CandidateRim"
    else:
        _torus(root,.215,model_radius,model_width,rubber)
        _torus(root,.198,.224,.074,metal)
    if zontes_candidate:
        WheelDetails.populate(root,black,metal)
    else:
        _cylinder(root,Vector3.ZERO,.056,.105,black)
    for i in range(5):
        var a:=TAU*float(i)/5.0
        for sign_value in [-1.0,1.0]:
            var side:=float(sign_value)
            var outer:=Vector3(cos(a+side*.12)*.207,side*.025,sin(a+side*.12)*.207)
            var inner:=Vector3(cos(a)*.045,side*.025,sin(a)*.045)
            _fixed_link(root,inner,outer,.012,black)
    var disc_radius:=.15 if front else (.115 if model_width>.12 else .11)
    if disc==null:
        _cylinder(root,Vector3(0,.045,0),disc_radius,.006,metal)
    else:
        var mount:=Node3D.new()
        mount.name="QualifiedBrakeEnvelope"
        root.add_child(mount)
        mount.position=Vector3(0,.045,0) # existing provisional fixture offset
        mount.add_child(disc)
    if not zontes_candidate:
        _cylinder(root,Vector3(0,.051,0),.052,.008,black)

func build(chassis: MeshInstance3D,wheel_nodes: Array[MeshInstance3D],zontes_candidate: bool=false,brake_folder: String="") -> bool:
    var discs: Array[Node3D]=[]
    if not brake_folder.is_empty():
        if not zontes_candidate:
            return false
        var loaded:=BrakeAssets.new().load_pair(brake_folder)
        if loaded.has("error"):
            push_error(str(loaded["error"]))
            return false
        discs.assign(loaded["nodes"])
    body=chassis
    wheels=wheel_nodes
    tyre_nodes.clear()
    body.mesh=null
    orange=_mat(Color(.95,.29,.035),.33,.12)
    blue=_mat(Color(.075,.25,.64),.33,.12)
    black=_mat(Color(.055,.062,.07),.64,.15)
    rubber=_mat(Color(.025,.027,.031),.92)
    metal=_mat(Color(.43,.46,.49),.30,.72)
    fabric=_mat(Color(.16,.19,.23),.92)
    visor=_mat(Color(.035,.06,.09),.16,.22)
    headlamp=_mat(Color(.90,.95,1),.23,0,true)
    tail=_mat(Color(.40,.025,.02),.24,0,true)
    tail.emission_energy_multiplier=.25
    tail_brake=_mat(Color(.95,.025,.012),.24,0,true)
    tail_brake.emission_energy_multiplier=1.5
    tail_off=_mat(Color(.20,.015,.015),.35)
    head_off=_mat(Color(.29,.32,.34),.28)
    head_high=_mat(Color(.90,.95,1),.23,0,true)
    head_high.emission_energy_multiplier=1.5
    indicator_off=_mat(Color(.22,.13,.035),.35)
    indicator_on=_mat(Color(1,.43,.025),.28,0,true)
    indicator_on.emission_energy_multiplier=2.0
    for i in range(2):
        var width: float = (.110 if i==0 else .130) if zontes_candidate else .11
        var radius: float = (17.0*.0254/2.0+.70*width) if zontes_candidate else .30
        _wheel(wheels[i],i==0,radius,width,discs[i] if discs.size()==2 else null,zontes_candidate)
    # Original stylized naked-bike geometry, fitted to the synthetic rig.
    _oval(body,Vector3(0,.11,.15),Vector3(.34,.32,.49),orange)
    _box(body,Vector3(0,.19,-.30),Vector3(.26,.09,.48),black)
    var tail_panel:=_box(body,Vector3(0,.125,-.56),Vector3(.25,.105,.32),blue)
    tail_panel.rotation.x=-.12
    tail_face=_box(body,Vector3(0,.16,-.735),Vector3(.16,.052,.045),tail_off)
    _box(body,Vector3(0,-.045,.04),Vector3(.24,.34,.30),metal)
    _box(body,Vector3(0,-.10,.26),Vector3(.25,.22,.07),black)
    for i in range(7):
        _box(body,Vector3(0,-.17+i*.035,.046),Vector3(.265,.014,.305),black)
    _oval(body,Vector3(0,-.225,-.065),Vector3(.26,.16,.34),black)
    for sign_value in [-1.0,1.0]:
        var s:=float(sign_value)
        var panel:=_box(body,Vector3(s*.163,.012,.16),Vector3(.048,.22,.34),blue)
        panel.rotation.x=.22
        _fixed_link(body,Vector3(s*.10,-.20,-.26),Vector3(s*.10,.19,.38),.024,black)
        _fixed_link(body,Vector3(s*.11,.10,-.47),Vector3(s*.11,-.20,.04),.019,black)
        _fixed_link(body,Vector3(s*.09,-.29,-.15),Vector3(s*.19,-.29,-.15),.015,metal)
    _fixed_link(body,Vector3(.10,-.17,.18),Vector3(.15,-.34,-.24),.029,metal)
    _fixed_link(body,Vector3(.15,-.34,-.24),Vector3(.17,-.18,-.56),.052,black)
    steering=Node3D.new()
    body.add_child(steering)
    steering.position=Vector3(0,.14,.40)
    _box(steering,Vector3(0,.095,.15),Vector3(.19,.19,.12),black)
    head_face=_box(steering,Vector3(0,.095,.217),Vector3(.148,.118,.016),head_off)
    # Provisional physical positions. Left is local +X in this rig.
    for side in [1.0,-1.0]:
        var x:=float(side)
        _fixed_link(steering,Vector3(x*.095,.04,.14),Vector3(x*.19,.04,.14),.009,black)
        indicators.append(_box(steering,Vector3(x*.21,.04,.14),Vector3(.055,.023,.032),indicator_off))
        _fixed_link(body,Vector3(x*.11,.10,-.62),Vector3(x*.19,.10,-.68),.009,black)
        indicators.append(_box(body,Vector3(x*.21,.10,-.69),Vector3(.055,.023,.032),indicator_off))
    # Rectangular LCD confirmed by owner photograph and distributor image.
    # Housing size and bracket pose remain provisional, not measured.
    var mount:=Node3D.new()
    body.add_child(mount)
    mount.position=Vector3(0,.39,.45)
    mount.rotation.x=deg_to_rad(-125.0)
    _box(mount,Vector3(0,0,-.013),Vector3(.19,.12,.026),black)
    var vp:=SubViewport.new()
    vp.size=Vector2i(640,400)
    vp.disable_3d=true
    vp.render_target_update_mode=SubViewport.UPDATE_WHEN_VISIBLE
    mount.add_child(vp)
    cluster=Cluster.new()
    vp.add_child(cluster)
    cluster.size=Vector2(640,400)
    var face:=QuadMesh.new()
    face.size=Vector2(.186,.11625)
    var display:=StandardMaterial3D.new()
    display.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
    display.albedo_texture=vp.get_texture()
    _instance(mount,face,display,Vector3(0,0,.001))
    _fixed_link(steering,Vector3(-.32,.19,-.055),Vector3(.32,.19,-.055),.016,metal)
    for sign_value in [-1.0,1.0]:
        var s:=float(sign_value)
        _fixed_link(steering,Vector3(s*.25,.19,-.055),Vector3(s*.36,.19,-.055),.022,rubber)
        _fixed_link(steering,Vector3(s*.29,.19,-.055),Vector3(s*.34,.16,.05),.009,metal)
        forks.append(_link(body,.035,metal))
        sliders.append(_link(body,.026,black))
        swingarms.append(_link(body,.043,black))
    var first_rider_node:=body.get_child_count()
    # Helmeted rider: presentation-only, attached to chassis with bent limbs.
    _oval(body,Vector3(0,.29,-.26),Vector3(.32,.24,.25),fabric)
    torso=_oval(body,Vector3(0,.53,-.18),Vector3(.38,.47,.25),fabric)
    torso.rotation.x=.24
    helmet=_oval(body,Vector3(0,.835,-.095),Vector3(.235,.255,.28),black)
    helmet_visor=_oval(body,Vector3(0,.845,.009),Vector3(.202,.112,.105),visor)
    for i in range(2):
        upper_arms.append(_link(body,.052,fabric))
        forearms.append(_link(body,.046,fabric))
        thighs.append(_link(body,.074,fabric))
        shins.append(_link(body,.060,fabric))
        hands.append(_oval(body,Vector3.ZERO,Vector3(.09,.08,.105),black))
        boots.append(_box(body,Vector3.ZERO,Vector3(.105,.09,.19),black))
    for idx in range(first_rider_node,body.get_child_count()):
        body.get_child(idx).set_meta("rider",true)
    return true

func _bend(a: Vector3,b: Vector3,bias: Vector3,l1: float,l2: float) -> Vector3:
    # Analytic two-link bend where reachable; visual fallback for unreachable
    # target rather than applying a force or changing the native wheel pose.
    var d:=b-a
    var length:=d.length()
    if length<.0001:
        return a+bias.normalized()*l1
    var axis:=d/length
    var along:=clampf((l1*l1-l2*l2+length*length)/(2*length),0,length)
    var sideways:=bias-axis*bias.dot(axis)
    if sideways.length_squared()<.0001:
        sideways=Vector3.RIGHT-axis*axis.x
    if sideways.length_squared()<.0001:
        sideways=Vector3.FORWARD-axis*axis.dot(Vector3.FORWARD)
    var height:=sqrt(maxf(0,l1*l1-along*along))
    if length>l1+l2:
        return a+d*(l1/(l1+l2))
    return a+axis*along+sideways.normalized()*height

func update_pose(state: Dictionary) -> void:
    if body==null or steering==null:
        return
    if detail:
        detail.pose(state)
    elif state.get("physics03",false):
        for i in range(tyre_nodes.size()):
            TyreMesh.deform(tyre_nodes[i],state["wheels"][i]["tyre"],rubber.albedo_color)
    var front: Vector3=body.to_local(wheels[0].global_position)
    var rear: Vector3=body.to_local(wheels[1].global_position)
    var caster:=deg_to_rad(25.0)
    var axis:=Vector3(0,cos(caster),-sin(caster))
    steering.quaternion=Quaternion(axis,float(state["wheels"][0]["steer_rad"]))
    var shift:=float(state.get("rider_offset_m",0.0))
    torso.position.x=shift*.71
    torso.rotation.z=-shift*1.6
    helmet.position.x=shift
    helmet.rotation.z=torso.rotation.z
    helmet_visor.position.x=shift
    helmet_visor.rotation.z=torso.rotation.z
    if detail:
        var pose: Dictionary=state.structure.torso
        var hip:=body.to_local(pose.position)
        var relative:=body.global_basis.inverse()*Basis(pose.rotation as Quaternion)
        torso.position=hip+relative*Vector3(0,.075,-.02)
        torso.rotation.z=relative.get_euler().z
        helmet.position=hip+relative*Vector3(0,.397,.05)
        helmet_visor.position=helmet.position+relative*Vector3(0,.01,.104)
        helmet.rotation.z=torso.rotation.z
        helmet_visor.rotation.z=torso.rotation.z
        shift=torso.position.x
    for i in range(2):
        var s: float=-1.0 if i==0 else 1.0
        var top: Vector3=steering.transform*Vector3(s*.085,0,0)
        var axle: Vector3=front+steering.basis*Vector3(s*.085,0,0)
        var middle:=top.lerp(axle,.55)
        _place_link(forks[i],top,middle)
        _place_link(sliders[i],middle,axle)
        _place_link(swingarms[i],Vector3(s*.10,-.17,-.15),rear+Vector3(s*.075,0,0))
        var shoulder:=Vector3(s*.145+shift*.9,.64,-.14)
        var hand: Vector3=steering.transform*Vector3(s*.305,.19,-.055)
        if detail:
            var grip: Node3D=detail.asset.find_child("BR_RIGHT_GRIP" if i==0 else "BR_LEFT_GRIP",true,false)
            if state.structure.bars.connected:
                hand=body.to_local(grip.global_position)
            else:
                hand=shoulder+Vector3(s*.10,-.44,.15)
        var elbow:=_bend(shoulder,hand,Vector3(s*.7,-1,-.1),.30,.28)
        _place_link(upper_arms[i],shoulder,elbow)
        _place_link(forearms[i],elbow,hand)
        hands[i].position=hand
        hands[i].quaternion=steering.quaternion
        var hip:=Vector3(s*.125,.265,-.25)
        var foot:=Vector3(s*.15,-.28,-.15)
        var support: Array=state.get("foot_support_candidate",[])
        var leg_length:=.42
        if support.size()==2:
            # Native support is left (+X) first; this rig loops right first.
            var f: Dictionary=support[1-i]
            var deployment:=float(f.get("deployment",0.0))
            var sole: Vector3=f.get("sole_local",Vector3.ZERO)
            if deployment>0.0:
                foot=foot.lerp(sole+Vector3(0,.07,-.055),deployment)
                # Provisional visual reach for the reduced support model.
                leg_length=maxf(.42,hip.distance_to(foot)*.51)
        var knee:=_bend(hip,foot,Vector3(s*.6,0,1),leg_length,leg_length)
        _place_link(thighs[i],hip,knee)
        _place_link(shins[i],knee,foot)
        boots[i].position=foot+Vector3(0,-.025,.055)

func set_cockpit(enabled: bool) -> void:
    if helmet!=null:
        helmet.visible=not enabled
        helmet_visor.visible=not enabled

func update_instruments(state: Dictionary, trip_m: float) -> void:
    if cluster!=null:
        cluster.update_state(state,trip_m)

func instrument_mode() -> void:
    if cluster!=null:
        cluster.mode_button()

func instrument_reset(trip_m: float) -> void:
    if cluster!=null:
        cluster.set_button(trip_m)

func reset_instruments() -> void:
    if cluster!=null:
        cluster.reset_trip()

func instrument_short_set() -> void:
    if cluster!=null:
        cluster.short_set()

func instrument_long_mod() -> void:
    if cluster!=null:
        cluster.long_mod()

func instrument_self_check() -> void:
    if cluster!=null:
        cluster.begin_self_check()

func update_electrics(e: Dictionary) -> void:
    if indicators.size()!=4 or cluster==null:
        return
    for i in range(4):
        indicators[i].material_override=indicator_on if bool(e["left" if i<2 else "right"]) else indicator_off
    head_face.material_override=head_high if e["high"] else headlamp if e["headlamp"] else head_off
    tail_face.material_override=tail_brake if e["brake"] else tail if e["position"] else tail_off
    cluster.set_electrical_state(not bool(e["acknowledging"]),bool(e["left"]),bool(e["right"]),bool(e["high"]))
    if e["begin_lcd_check"]:
        cluster.begin_self_check()
    cluster.advance_presentation(float(e["presentation_dt"]))
