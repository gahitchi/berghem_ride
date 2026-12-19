# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
# Separate upstream comparison scene. No production or Zontes admission.
const Metrics = preload("res://diagnostic_metrics.gd")
const BikeVisual = preload("res://bike_visual.gd")
const Electrics = preload("res://ride_electrics.gd")
const RideCamera = preload("res://ride_camera.gd")
const RideActuators = preload("res://ride_actuators.gd")
const RideHUD = preload("res://ride_hud.gd")
const RideSessionMenu = preload("res://ride_session_menu.gd")
const RouteGuide = preload("res://br01_route_guide.gd")
const RideAudio = preload("res://ride_audio.gd")
const SurfaceAppearance = preload("res://br01_surface_appearance.gd")
const Roadside = preload("res://br01_roadside.gd")
const RegionalStream = preload("res://regional_stream.gd")
var visual_stream
var visual_stream_sha := ""
var streamed_layers: Dictionary={}
var stream_expected_pedestrian: Variant=null
var stream_expected_buildings: Variant=null
var stream_status: Label
const MAX_PAYLOAD := 96 + 65536*16 + 131072*20
var metrics = Metrics.new()
var world: RefCounted
var payload: PackedByteArray
var checksum := ""
var state: Dictionary = {}
var chassis: MeshInstance3D
var wheels: Array[MeshInstance3D] = []
var camera: Camera3D
var bike_visual: RefCounted
var electrics = Electrics.new()
var accepted_braking := false
var electrical_lamps := 0
var kill_enabled := true
var stand_down := false
var fallen := false
var left_available_surface := false
var session_menu
var ride_location := "BR-01"
var fallen_ticks := 0
var ride_camera: RefCounted
var ride_hud: Control
var last_position := Vector3.ZERO
var trip_m := 0.0
var presentation_ready := false
var set_pressed_msec := -1
var mod_pressed_msec := -1
var external_hud := false
var label: Label
var speed := 0.0
var assist := false
var progressive := false
var keyboard_riding := false
var road_dynamics := false
var response02 := false
var physics03 := false
var damage := 0
var contact_settings := PackedFloat64Array()
var actuators := RideActuators.new()
var pending_shift := 0
var running := false
var focused := true
var failed := false
var gear := 0
var clutch := 0.0
var ticks := 4
var notice := ""
var road_preview := false
var c04_manifest_sha := ""
var c04_visual_ready := false
var c04_probes: PackedByteArray
var c04_wall_probes: PackedByteArray
var corridor_parts: Array[Dictionary]=[]
var corridor_start := ""
var powertrain_candidate := false
var brake_asset_folder := ""
var rear_preload_mm := 10.0
var preload_override := false
var candidate_abs := true
var terrain_preview := false
var terrain_support_sha := ""
var terrain_support_parts: Array[Dictionary]=[]
var terrain_probe_points: Array[Vector3]=[]
var unsupported_ticks:=0
var terrain_visible := false
var pedestrian_manifest_sha := ""
var support_requested := false
var support_payload: PackedByteArray
var support_sha := ""
var support_visual_sha := ""
var facades_requested := false
var facades_payload: PackedByteArray
var c04_review_start := ""
var c04_panorama := false
var castle_overlook: Dictionary = {}
var castle_arrival := Vector2.ZERO
var castle_view := false
var castle_hint: Label
var facades_sha := ""
var facades_visual_sha := ""
var facades_pedestrian_sha: Variant=null
var buildings_manifest_sha := ""
var road_spawn: Array = []
var road_bounds := AABB()
var road_instance: MeshInstance3D
var road_appearance
var surface_diagnostic:=false
var roadside
var roadside_evidence:=false
var route_guide: Control
var navigation_guide_sha: String=""
var ride_audio
var perf_elapsed := 0.0
var perf_text := ""

func _ready() -> void:
    var hud := CanvasLayer.new()
    add_child(hud)
    label = Label.new()
    hud.add_child(label)
    label.position = Vector2(16,16)
    var args := OS.get_cmdline_user_args()
    while args.size()>0:
        var flag: String = args[-1]
        if flag in ["--refine-elastic-01","--refine-damage-01"]:
            damage=3 if flag=="--refine-elastic-01" else 4
        elif flag=="--quarter-damage-01":
            damage=6
        elif flag=="--damage-01":
            damage=2
        elif flag=="--elastic-01":
            damage=1
        elif flag in ["--dynamics-candidate","--response-02","--physics-03"] and not road_dynamics:
            physics03=flag=="--physics-03"
            response02=physics03 or flag=="--response-02"
            road_dynamics=true
        elif flag=="--keyboard-riding" and not keyboard_riding:
            keyboard_riding=true
        elif flag=="--lean-assist" and not assist:
            assist=true
        elif flag=="--progressive-clutch" and not progressive:
            progressive=true
        elif flag.begins_with("--c04-preview=") and c04_manifest_sha.is_empty():
            c04_manifest_sha=flag.trim_prefix("--c04-preview=")
            if c04_manifest_sha.length()!=64:
                _fail("Invalid C04 manifest digest")
                return
        elif flag.begins_with("--review-start=") and c04_review_start.is_empty():
            c04_review_start=flag.trim_prefix("--review-start=")
        elif flag=="--road-preview" and not road_preview:
            road_preview=true
        elif flag=="--facade-collision" and not facades_requested:
            facades_requested=true
        elif flag=="--pedestrian-support" and not support_requested:
            support_requested=true
        elif flag.begins_with("--navigation-guide=") and navigation_guide_sha.is_empty():
            navigation_guide_sha=flag.trim_prefix("--navigation-guide=")
            if navigation_guide_sha.length()!=64:
                _fail("Invalid navigation guide digest")
                return
        elif flag.begins_with("--visual-stream=") and visual_stream_sha.is_empty():
            visual_stream_sha=flag.trim_prefix("--visual-stream=")
            if visual_stream_sha.length()!=64:
                _fail("Invalid visual stream manifest digest")
                return
        elif flag.begins_with("--terrain-support=") and terrain_support_sha.is_empty():
            terrain_support_sha=flag.trim_prefix("--terrain-support=")
            if terrain_support_sha.length()!=64:
                _fail("Invalid terrain support manifest digest")
                return
        elif flag=="--terrain-preview" and not terrain_preview:
            terrain_preview=true
        elif flag=="--powertrain-candidate" and not powertrain_candidate:
            powertrain_candidate=true
        elif flag.begins_with("--brake-assets=") and brake_asset_folder.is_empty():
            brake_asset_folder=flag.trim_prefix("--brake-assets=")
            if not brake_asset_folder.is_absolute_path():
                _fail("Brake assets require an absolute folder")
                return
        elif flag.begins_with("--rear-preload-mm=") and not preload_override:
            var raw:=flag.trim_prefix("--rear-preload-mm=")
            if not raw.is_valid_float():
                _fail("Invalid rear preload")
                return
            rear_preload_mm=raw.to_float()
            preload_override=true
        elif flag.begins_with("--contact=") and contact_settings.is_empty():
            var values:=flag.trim_prefix("--contact=").split(",")
            if values.size()!=3:
                _fail("Expected simulated front and rear pressures and grip multiplier")
                return
            for value in values:
                if not value.is_valid_float():
                    _fail("Invalid contact condition")
                    return
                contact_settings.append(value.to_float())
        elif flag=="--abs-off" and candidate_abs:
            candidate_abs=false
        else:
            break
        args.remove_at(args.size()-1)
    if damage and not (road_preview and physics03):
        _fail("Damage 01 needs the Physics 03 road profile")
        return
    if not contact_settings.is_empty() and not physics03:
        _fail("Contact conditions require --physics-03")
        return
    if not is_finite(rear_preload_mm) or rear_preload_mm<0 or rear_preload_mm>30 or ((preload_override or not candidate_abs) and not powertrain_candidate):
        _fail("Rear preload 0–30 mm and ABS override require candidate mode")
        return
    if not brake_asset_folder.is_empty() and not (road_preview and powertrain_candidate):
        _fail("Brake assets require road-preview and powertrain-candidate modes")
        return
    if not c04_manifest_sha.is_empty() and (not road_preview or not powertrain_candidate or terrain_preview or support_requested or facades_requested or not visual_stream_sha.is_empty() or not terrain_support_sha.is_empty() or not navigation_guide_sha.is_empty()):
        _fail("C04 requires a single native ground and no legacy environment overlays")
        return
    if powertrain_candidate and not road_preview:
        _fail("Candidate powertrain requires road-preview mode")
        return
    if road_dynamics and not keyboard_riding:
        _fail("Road dynamics requires the rider input profile")
        return
    if keyboard_riding:
        if not powertrain_candidate:
            _fail("Rider controls require the road candidate")
            return
        if actuators.load_settings()!=OK:
            push_warning("Invalid ride-controls.cfg; using default keyboard rates")
        external_hud=true
    if not terrain_support_sha.is_empty() and not (road_preview and powertrain_candidate and terrain_preview):
        _fail("Terrain support requires explicit terrain ride preview")
        return
    if (support_requested or facades_requested) and not (road_preview and powertrain_candidate):
        _fail("Environmental collision requires candidate road mode")
        return
    if (terrain_preview or not visual_stream_sha.is_empty() or not navigation_guide_sha.is_empty()) and not road_preview:
        _fail("Terrain preview requires road-preview mode")
        return
    if args.size()<1 or args.size()>2:
        _fail("Supply engineering ground directory and optional initial speed")
        return
    if args.size()==2:
        if not args[1].is_valid_float():
            _fail("Invalid initial speed")
            return
        speed=args[1].to_float()
    if not is_finite(speed) or speed<0 or speed>20 or Engine.physics_ticks_per_second<=0 or 240%Engine.physics_ticks_per_second!=0:
        _fail("Invalid speed or tick schedule")
        return
    ticks=int(240/Engine.physics_ticks_per_second)
    var folder: String=args[0]
    var mf:=FileAccess.open(folder.path_join("manifest.json"),FileAccess.READ)
    if mf==null or mf.get_length()>32*1024*1024:
        _fail("Missing engineering manifest")
        return
    var m=JSON.parse_string(mf.get_as_text())
    mf.close()
    if not m is Dictionary or m.get("production_admitted",true)!=false:
        _fail("Invalid diagnostic manifest")
        return
    if road_preview:
        if not c04_manifest_sha.is_empty():
            if not _validate_c04(folder,m):
                _fail("C04 diagnostic identity rejected")
                return
            ride_location="Colle Aperto C04" if corridor_parts.is_empty() else "Funicolare Bassa to San Vigilio"
        elif m.get("kind","")!="br01_experimental_road_riding" or m.get("source_member_sha256","")!="48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e" or m.get("terrain_road_fusion",true)!=false:
            _fail("Only explicit BR-01 road preview accepted")
            return
        var zone_binding: Variant=m.get("detailed_zone",null)
        if zone_binding is Dictionary and zone_binding.get("id")=="colle-aperto-01":
            ride_location="Colle Aperto"
        road_spawn=m.get("spawn",[])
        if not c04_review_start.is_empty():
            var starts: Variant=m.get("review_starts",null)
            if c04_manifest_sha.is_empty() or corridor_parts.is_empty() or not starts is Dictionary or not starts.has(c04_review_start):
                _fail("Unknown corridor review start")
                return
            var review: Variant=starts[c04_review_start]
            if not review is Dictionary or not review.get("spawn") is Array:
                _fail("Invalid corridor review start")
                return
            var start_id: String=str(review.get("start_part",""))
            if not corridor_parts.any(func(part): return part["id"]==start_id):
                _fail("Unknown corridor review tile")
                return
            corridor_start=start_id
            road_spawn=review["spawn"]
            ride_location=c04_review_start.replace("-"," ").capitalize()
        if road_spawn.size()!=4:
            _fail("Road spawn missing")
            return
        for v in road_spawn:
            if not (v is float or v is int) or not is_finite(float(v)):
                _fail("Invalid road spawn")
                return
    elif m.get("tile_id","")!="synthetic-engineering-ground-v1" or m.get("synthetic_geometry",false)!=true:
        _fail("Only synthetic engineering ground is permitted")
        return
    checksum=str(m.get("payload_sha256",""))
    var start_folder:=folder if corridor_start.is_empty() else folder.path_join(corridor_start)
    if not corridor_parts.is_empty():
        for part in corridor_parts:
            if part["id"]==corridor_start:
                checksum=part["sha"]
                m["payload_bytes"]=part["data"].size()
    var file:=FileAccess.open(start_folder.path_join("mesh.brmesh"),FileAccess.READ)
    if file==null or file.get_length()>MAX_PAYLOAD or file.get_length()!=int(m.get("payload_bytes",-1)):
        _fail("Invalid mesh")
        return
    payload=file.get_buffer(file.get_length())
    file.close()
    if not ClassDB.class_exists("BRJoltBike"):
        _fail("Native baseline extension unavailable")
        return
    world=ClassDB.instantiate("BRJoltBike")
    if support_requested and not _read_support(folder,m):
        _fail("Pedestrian support identity rejected")
        return
    if not terrain_support_sha.is_empty() and not _read_terrain_support(folder,m):
        _fail("Terrain support identity rejected")
        return
    if facades_requested and not _read_facades(folder,m):
        _fail("Facade collision identity rejected")
        return
    if not corridor_parts.is_empty() and m.has("corridor_facade_sha256"):
        facades_sha=str(m["corridor_facade_sha256"])
        facades_payload=_c04_read(folder.path_join("corridor-facades.brmesh"),facades_sha,4*1024*1024)
        if facades_payload.is_empty() or not m.has("departure_sha256"):
            _fail("Corridor facade collision identity rejected")
            return
        if m.has("mura_facade_sha256"):
            facades_sha=str(m["mura_facade_sha256"])
            facades_payload=_c04_read(folder.path_join("mura-facades.brmesh"),facades_sha,4*1024*1024)
            if facades_payload.is_empty() or not m.has("mura_sha256"):
                _fail("Mura facade collision identity rejected")
                return
        if m.has("hills_facade_sha256"):
            facades_sha=str(m["hills_facade_sha256"])
            facades_payload=_c04_read(folder.path_join("west-hills-facades.brmesh"),facades_sha,4*1024*1024)
            if facades_payload.is_empty() or not m.has("hills_sha256"):
                _fail("Western corridor facade collision identity rejected")
                return
        if m.has("castle_facade_sha256"):
            facades_sha=str(m["castle_facade_sha256"])
            facades_payload=_c04_read(folder.path_join("castle-facades.brmesh"),facades_sha,4*1024*1024)
            if facades_payload.is_empty():
                _fail("San Vigilio facade collision identity rejected")
                return
            castle_overlook=m["castle_overlook"]
            var arrival: Array=m["review_starts"]["castle-forecourt"]["spawn"]
            castle_arrival=Vector2(arrival[0],arrival[1])
            castle_hint=Label.new()
            hud.add_child(castle_hint)
            castle_hint.set_anchors_and_offsets_preset(Control.PRESET_CENTER_BOTTOM)
            castle_hint.offset_left=-284
            castle_hint.offset_right=284
            castle_hint.offset_top=-48
            castle_hint.offset_bottom=-18
            castle_hint.horizontal_alignment=HORIZONTAL_ALIGNMENT_CENTER
            castle_hint.add_theme_constant_override("outline_size",6)
            castle_hint.mouse_filter=Control.MOUSE_FILTER_IGNORE
            castle_hint.hide()
    if not _reset():
        return
    var ground:=MeshInstance3D.new()
    ground.mesh=world.render_ground()
    if ground.mesh==null:
        _fail("Ground presentation unavailable")
        return
    road_bounds=ground.get_aabb()
    for part in corridor_parts:
        var bounds: AABB=part["bounds"]
        road_bounds=road_bounds.merge(bounds)
    if support_requested:
        var support_mesh: ArrayMesh=world.render_road_overlay(support_payload,support_sha)
        if support_mesh==null:
            _fail("Support bounds unavailable")
            return
        road_bounds=road_bounds.merge(support_mesh.get_aabb())
    for part in terrain_support_parts:
        var terrain_mesh: ArrayMesh=world.render_road_overlay(part["data"],part["sha"])
        if terrain_mesh==null:
            _fail("Terrain support bounds unavailable")
            return
        road_bounds=road_bounds.merge(terrain_mesh.get_aabb())
        var arrays:=terrain_mesh.surface_get_arrays(0)
        var v: PackedVector3Array=arrays[Mesh.ARRAY_VERTEX]
        var idx: PackedInt32Array=arrays[Mesh.ARRAY_INDEX]
        var largest:=0.0
        var probe:=Vector3.ZERO
        for i in range(0,idx.size(),3):
            var a: Vector3=v[idx[i]]
            var b: Vector3=v[idx[i+1]]
            var c: Vector3=v[idx[i+2]]
            var area:=absf((b-a).cross(c-a).y)
            if area>largest:
                largest=area
                probe=(a+b+c)/3.0
        if largest<=0 or world.support_below(probe+Vector3.UP*.1,.2)!=3:
            _fail("Native terrain ray qualification failed")
            return
        terrain_probe_points.append(probe)
    ground.material_override=_material(Color(0.24,0.25,0.26) if road_preview else Color(0.35,0.40,0.37))
    add_child(ground)
    if not c04_manifest_sha.is_empty():
        if not _load_c04_visuals(folder,m):
            _fail("C04 visual reference rejected")
            return
        ground.hide()
        c04_visual_ready=true
    elif road_preview:
        road_instance=ground
        road_appearance=SurfaceAppearance.new()
        if not road_appearance.configure(ground.mesh,m):
            _fail("Road presentation source ranges rejected")
            return
        road_appearance.apply(ground,false)
    if road_preview and c04_manifest_sha.is_empty():
        if not visual_stream_sha.is_empty() and not _configure_visual_stream(folder,m,hud):
            _fail("Ride visual stream binding rejected")
            return
        var buildings_ok:=_load_overlay(folder,checksum,"buildings","br01_volumetric_building_overlay","source_member_sha256","48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e",Color(.67,.61,.52))
        _load_overlay(folder,checksum,"walls","br01_wall_overlay","source_member_sha256","48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e",Color(.53,.49,.42))
        _load_overlay(folder,checksum,"retaining","br01_retaining_overlay","source_member_sha256","48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e",Color(.46,.45,.40))
        var pedestrian_ok:=_load_overlay(folder,checksum,"pedestrian","br01_pedestrian_overlay","source_member_sha256","48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e",Color(.53,.51,.48))
        if facades_requested and (not buildings_ok or buildings_manifest_sha!=facades_visual_sha or (facades_pedestrian_sha==null and not pedestrian_manifest_sha.is_empty()) or (facades_pedestrian_sha!=null and (not pedestrian_ok or pedestrian_manifest_sha!=facades_pedestrian_sha))):
            _fail("Facade collision requires matching visible source geometry")
            return
        if support_requested and (not pedestrian_ok or pedestrian_manifest_sha!=support_visual_sha):
            _fail("Support requires matching visible pedestrian geometry")
            return
        if streamed_layers.has("terrain") and ((stream_expected_pedestrian==null and not pedestrian_manifest_sha.is_empty()) or (stream_expected_pedestrian!=null and (not pedestrian_ok or pedestrian_manifest_sha!=stream_expected_pedestrian))):
            _fail("Stream terrain requires accepted permanent pedestrian mask")
            return
        if streamed_layers.has("terrain") and stream_expected_buildings!=null:
            var actual_buildings: String=str(streamed_layers.get("buildings",buildings_manifest_sha))
            if not buildings_ok or actual_buildings!=stream_expected_buildings:
                _fail("Stream terrain requires matching visible building mask")
                return
        if terrain_preview:
            terrain_visible=_load_overlay(folder,checksum,"terrain","br01_visual_terrain_overlay","source_mosaic_sha256","77c910b8f3596eeb6dfc0a923eff0e2d4b14274ed6a3f3b1b111de799a373e6b",Color(.30,.39,.24))
        if not terrain_support_parts.is_empty() and not terrain_visible:
            _fail("Terrain support requires matching visible terrain")
            return
    if road_preview and c04_manifest_sha.is_empty() and FileAccess.file_exists(folder.path_join("roadside.json")):
        roadside=Roadside.new()
        if roadside.configure(folder,checksum,m.get("origin_east_north_height",[])):
            add_child(roadside)
        else:
            roadside.free()
            roadside=null
            push_warning("Roadside point inventory rejected")
    if road_preview:
        var env:=WorldEnvironment.new()
        var settings:=Environment.new()
        var sky:=Sky.new()
        var sky_material:=ProceduralSkyMaterial.new()
        sky_material.sky_top_color=Color(.25,.45,.69)
        sky_material.sky_horizon_color=Color(.74,.82,.89)
        sky_material.ground_bottom_color=Color(.28,.30,.29)
        sky_material.ground_horizon_color=Color(.70,.76,.80)
        sky.sky_material=sky_material
        settings.background_mode=Environment.BG_SKY
        settings.sky=sky
        settings.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
        settings.ambient_light_color=Color(.79,.85,.94)
        settings.ambient_light_energy=.55
        c04_panorama=m.has("panorama_sha256") and not corridor_parts.is_empty()
        if c04_panorama:
            settings.fog_enabled=true
            settings.fog_light_color=Color(.68,.77,.84)
            settings.fog_density=.00046
            settings.fog_sky_affect=.25
        env.environment=settings
        add_child(env)
    chassis=MeshInstance3D.new()
    var box:=BoxMesh.new()
    box.size=Vector3(.30,.38,.76)
    chassis.mesh=box
    chassis.material_override=_material(Color(.93,.39,.10))
    add_child(chassis)
    for i in range(2):
        var wheel:=MeshInstance3D.new()
        var cylinder:=CylinderMesh.new()
        cylinder.top_radius=.30
        cylinder.bottom_radius=.30
        cylinder.height=.11
        wheel.mesh=cylinder
        wheel.material_override=_material(Color(.12,.12,.14))
        var mark:=MeshInstance3D.new()
        var mark_mesh:=BoxMesh.new()
        mark_mesh.size=Vector3(.035,.012,.12)
        mark.mesh=mark_mesh
        mark.position=Vector3(.14,.061,0)
        mark.material_override=_material(Color(.9,.8,.4))
        wheel.add_child(mark)
        add_child(wheel)
        wheels.append(wheel)
    if road_preview:
        bike_visual=BikeVisual.new()
        if not bike_visual.build(chassis,wheels,powertrain_candidate,brake_asset_folder):
            _fail("Requested brake asset set rejected; see asset error")
            return
    if damage:
        bike_visual.detail=preload("res://structure_visual.gd").new()
        if not bike_visual.detail.attach(bike_visual):
            _fail("Damage 01 needs the Reconstruction 02 asset")
            return
    camera=Camera3D.new()
    add_child(camera)
    camera.current=true
    camera.far=5700 if c04_panorama else 400
    if road_preview:
        ride_camera=RideCamera.new()
        ride_hud=RideHUD.new()
        hud.add_child(ride_hud)
        ride_hud.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
        label.hide()
        var guide_data: Variant=m.get("route_guide",null)
        if not navigation_guide_sha.is_empty():
            if guide_data!=null or m.get("selection_method")!="regional_source_seam_component":
                _fail("Regional navigation guide cannot replace a municipal guide")
                return
            guide_data=_read_navigation_guide(folder,m)
            if guide_data==null:
                _fail("Regional navigation guide identity rejected")
                return
        if guide_data!=null:
            route_guide=RouteGuide.new()
            if not route_guide.configure(guide_data,Vector2(float(road_spawn[0]),float(road_spawn[1]))):
                route_guide.free()
                route_guide=null
                _fail("Invalid route guide")
                return
            hud.add_child(route_guide)
            route_guide.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_RIGHT)
            route_guide.offset_left=-300
            route_guide.offset_right=-18
            route_guide.offset_top=-226
            route_guide.offset_bottom=-18
        if powertrain_candidate:
            ride_audio=RideAudio.new()
            add_child(ride_audio)
        presentation_ready=true
        session_menu=RideSessionMenu.new()
        session_menu.keyboard_riding=keyboard_riding
        hud.add_child(session_menu)
        session_menu.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
        session_menu.resume_requested.connect(request_resume)
        session_menu.restart_requested.connect(request_restart)
        session_menu.quit_requested.connect(func():get_tree().quit())
        ride_hud.show_help(false)
        ride_hud.set_keyboard_riding(keyboard_riding)
        if response02:
            session_menu.controls_label.text+="\nRight mouse drag  |  Look around"
            ride_hud.help_text.text+="\nRight mouse drag  |  Look around"
    var light:=DirectionalLight3D.new()
    add_child(light)
    light.rotation_degrees=Vector3(-50,-30,0)
    light.shadow_enabled=true
    _mirror()
    if visual_stream!=null:
        visual_stream.update_focus(Vector2(chassis.position.x,chassis.position.z))
    _refresh_session_menu()

func _read_navigation_guide(folder: String,road_manifest: Dictionary) -> Variant:
    var file:=FileAccess.open(folder.path_join("navigation/guide.json"),FileAccess.READ)
    if file==null or file.get_length()>1024*1024:
        return null
    var raw:=file.get_buffer(file.get_length())
    file.close()
    var hash:=HashingContext.new()
    hash.start(HashingContext.HASH_SHA256)
    hash.update(raw)
    if hash.finish().hex_encode()!=navigation_guide_sha:
        return null
    var guide: Variant=JSON.parse_string(raw.get_string_from_utf8())
    if not guide is Dictionary or guide.get("guide_kind")!="regional_diagnostic_path" or guide.get("road_payload_sha256")!=checksum or guide.get("origin_east_north_height")!=road_manifest.get("origin_east_north_height"):
        return null
    return guide

# The overlay is optional and visual-only. It shares the road origin but
# is never registered in the motorcycle physics world.
func _load_overlay(folder: String, road_sha: String, layer: String, kind: String, source_field: String, source_sha: String, tint: Color) -> bool:
    if streamed_layers.has(layer):
        return true
    var root := folder.path_join(layer)
    if not FileAccess.file_exists(root.path_join(layer+".json")):
        return false
    var mf:=FileAccess.open(root.path_join(layer+".json"),FileAccess.READ)
    if mf==null or mf.get_length()>4*1024*1024:
        push_warning(layer+" overlay manifest rejected")
        return false
    var raw:=mf.get_buffer(mf.get_length())
    mf.close()
    var m=JSON.parse_string(raw.get_string_from_utf8())
    if not m is Dictionary or m.get("kind","")!=kind or m.get("road_payload_sha256","")!=road_sha or m.get(source_field,"")!=source_sha or m.get("production_admitted",true)!=false or m.get("visual_only",false)!=true:
        push_warning(layer+" overlay identity rejected")
        return false
    if layer=="terrain" and (m.get("horizontal_hypothesis","")!="numeric_identity_only" or m.get("vertical_datum_verified",true)!=false or m.get("collision_enabled",true)!=false):
        push_warning("Terrain hypothesis not explicitly declared")
        return false
    if layer=="terrain":
        var expected: Variant=m.get("pedestrian_manifest_sha256",null)
        if (expected==null and not pedestrian_manifest_sha.is_empty()) or (expected!=null and (pedestrian_manifest_sha.is_empty() or expected!=pedestrian_manifest_sha)):
            push_warning("Terrain pedestrian mask identity rejected")
            return false
    if layer=="terrain":
        var expected_buildings: Variant=m.get("buildings_manifest_sha256",null)
        var actual_buildings: String=str(streamed_layers.get("buildings",buildings_manifest_sha))
        if expected_buildings!=null and actual_buildings!=expected_buildings:
            push_warning("Terrain building mask identity rejected")
            return false
    if layer=="pedestrian" and m.get("collision_enabled",true)!=false:
        return false
    var rows=m.get("parts",[])
    if layer=="pedestrian" and rows is Array and rows.is_empty() and m.get("payload_bytes",-1)==0:
        var empty_hash:=HashingContext.new()
        empty_hash.start(HashingContext.HASH_SHA256)
        empty_hash.update(raw)
        pedestrian_manifest_sha=empty_hash.finish().hex_encode()
        return true
    if not rows is Array or rows.size()>64 or rows.is_empty():
        push_warning(layer+" overlay budget rejected or empty")
        return false
    var staged := Node3D.new()
    var total:=0
    var seen: Dictionary={}
    var scenery_material:=SurfaceAppearance.scenery(layer,tint,ride_location=="Colle Aperto")
    var feature_palette:=layer=="buildings" and ride_location=="Colle Aperto"
    if feature_palette:
        scenery_material.set_shader_parameter("vertex_palette",true)
        scenery_material.set_shader_parameter("building_feature_palette",true)
    for row in rows:
        if not row is Dictionary:
            staged.free()
            return false
        var name:=str(row.get("id",""))
        if not name.begins_with(layer+"-") or not name.trim_prefix(layer+"-").is_valid_int() or seen.has(name):
            staged.free()
            push_warning(layer+" part identity rejected")
            return false
        seen[name]=true
        var file:=FileAccess.open(root.path_join(name).path_join("mesh.brmesh"),FileAccess.READ)
        if file==null or file.get_length()>MAX_PAYLOAD or file.get_length()!=int(row.get("payload_bytes",-1)):
            staged.free()
            push_warning(layer+" payload rejected")
            return false
        total+=file.get_length()
        if total>32*1024*1024:
            staged.free()
            return false
        var mesh: ArrayMesh=world.render_road_overlay(file.get_buffer(file.get_length()),str(row.get("payload_sha256","")))
        file.close()
        if mesh==null:
            staged.free()
            return false
        if feature_palette:
            mesh=SurfaceAppearance.building_palette(mesh,row,tint)
            if mesh==null:
                staged.free()
                push_warning("Building feature palette rejected")
                return false
        var instance:=MeshInstance3D.new()
        instance.mesh=mesh
        # Share the same material resource across the layer's batches.
        instance.material_override=scenery_material
        staged.add_child(instance)
    add_child(staged)
    if layer=="buildings":
        var building_hash:=HashingContext.new()
        building_hash.start(HashingContext.HASH_SHA256)
        building_hash.update(raw)
        buildings_manifest_sha=building_hash.finish().hex_encode()
    if layer=="pedestrian":
        var hash:=HashingContext.new()
        hash.start(HashingContext.HASH_SHA256)
        hash.update(raw)
        pedestrian_manifest_sha=hash.finish().hex_encode()
    return true

func _c04_read(path: String,expected: String,limit: int) -> PackedByteArray:
    var file:=FileAccess.open(path,FileAccess.READ)
    if file==null or file.get_length()<=0 or file.get_length()>limit:
        return PackedByteArray()
    var bytes:=file.get_buffer(file.get_length())
    file.close()
    var hash:=HashingContext.new()
    hash.start(HashingContext.HASH_SHA256)
    hash.update(bytes)
    if hash.finish().hex_encode()!=expected:
        return PackedByteArray()
    return bytes

func _validate_c04(folder: String,m: Dictionary) -> bool:
    if _manifest_digest(folder.path_join("manifest.json"))!=c04_manifest_sha or m.get("production_admitted")!=false or m.get("geographic_accuracy_verified")!=false:
        return false
    if m.get("kind")=="c04_primary_corridor_diagnostic":
        return _validate_corridor(folder,m)
    if m.get("structure_collision_enabled")!=false:
        return false
    if m.get("source_ground_sha256")!="f82edc60873827a572640c65d0a113ed5f8d51d4854f84bb9ac35ff61eca0905" or m.get("origin_east_north_height")!=[551120.0,5061740.0,360.0]:
        return false
    if m.get("spawn")!=[161.4814480630448,100.882688655518,-0.9222448709844101,-0.3866062569888759]:
        return false
    if m.get("original_probe_count")!=47090 or m.get("strict_native_triangle_retention")!=true:
        return false
    var native_count: int=int(m.get("native_probe_count",0))
    var probe_count:=47090+native_count
    if m.get("probe_count")!=probe_count or native_count<=0 or native_count>47090:
        return false
    if m.get("kind")=="c04_continuous_ground_ride_diagnostic":
        if m.get("payload_sha256")!="d5afb0cf8957f100b658db573577fbd1662bf4f827d6b2725fb4a79f53830b53" or native_count!=46786 or m.get("street_sha256")!="945962c728900f721405c757e28b8bd154e944d559017a2c3ca984b20295d94f":
            return false
    elif m.get("kind")=="c04_survey_terrain_ride_diagnostic":
        var wall_count: int=int(m.get("wall_triangle_count",0))
        if wall_count<=0 or wall_count>2048 or m.get("triangle_count")!=native_count+wall_count:
            return false
        c04_wall_probes=_c04_read(folder.path_join("wall-probes.f32"),str(m.get("wall_probe_sha256","")),2048*24)
        if c04_wall_probes.size()!=wall_count*24:
            return false
    else:
        return false
    c04_probes=_c04_read(folder.path_join("ground-probes.f32"),str(m.get("probe_sha256","")),2*1024*1024)
    return c04_probes.size()==probe_count*12

func _validate_corridor(folder: String,m: Dictionary) -> bool:
    if m.get("origin_east_north_height")!=[551120.0,5061740.0,360.0] or m.get("source_ground_sha256")!="b2a2d4d418c89dd4c0866e1a5689b2bc0371005cb08f9c6ff7bf00221cd05256" or m.get("source_member_sha256")!="48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e":
        return false
    if m.has("hills_sha256") != m.has("hills_facade_sha256") or (m.has("hills_sha256") and not m.has("mura_facade_sha256")):
        return false
    if m.has("castle_sha256") != m.has("castle_facade_sha256"):
        return false
    if m.has("castle_sha256"):
        var overlook: Variant=m.get("castle_overlook")
        var starts: Variant=m.get("review_starts")
        if not m.has("hills_sha256") or not overlook is Dictionary or not starts is Dictionary:
            return false
        var approach: Variant=starts.get("castle-forecourt")
        if not approach is Dictionary or not _finite_coordinate_list(approach.get("spawn"),4):
            return false
        for field in ["position","target"]:
            if not _finite_coordinate_list(overlook.get(field),3):
                return false
    var entries: Variant=m.get("parts")
    if not entries is Array or entries.size()<2 or entries.size()>17:
        return false
    var ids: Dictionary={}
    corridor_start=str(m.get("start_part",""))
    var validator:=RegEx.create_from_string("^(ground-[+-][0-9]+-[+-][0-9]+|colle-aperto(?:-apron)?)$")
    for row in entries:
        if not row is Dictionary:
            return false
        var id:=str(row.get("id",""))
        if validator.search(id)==null or ids.has(id):
            return false
        ids[id]=true
        var name:=folder.path_join(id)
        var sha:=str(row.get("payload_sha256",""))
        if id=="colle-aperto" and (sha!=m["source_ground_sha256"] or row.get("street_sha256")!="1be99dfbb5682a94c703fc0e5831dc0bd4e21d50f7c846ea631931a15561b310"):
            return false
        var payload_part:=_c04_read(name.path_join("mesh.brmesh"),sha,MAX_PAYLOAD)
        var probes:=_c04_read(name.path_join("ground-probes.f32"),str(row.get("probe_sha256","")),2*1024*1024)
        if payload_part.is_empty() or payload_part.size()!=int(row.get("payload_bytes",-1)) or probes.is_empty() or probes.size()!=int(row.get("probe_count",0))*12:
            return false
        var low:=Vector3(payload_part.decode_double(48),payload_part.decode_double(56),payload_part.decode_double(64))
        var high:=Vector3(payload_part.decode_double(72),payload_part.decode_double(80),payload_part.decode_double(88))
        corridor_parts.append({"id":id,"data":payload_part,"sha":sha,"street":row.get("street_sha256",""),
            "probes":probes,"bounds":AABB(low,high-low)})
    return corridor_start.begins_with("ground-") and ids.has(corridor_start) and ids.has("colle-aperto")

func _finite_coordinate_list(values: Variant,count: int) -> bool:
    if not values is Array or values.size()!=count:
        return false
    for item in values:
        if typeof(item) not in [TYPE_FLOAT,TYPE_INT] or not is_finite(float(item)):
            return false
    return true

func _load_c04_visuals(folder: String,m: Dictionary) -> bool:
    const LANDMARK_SHA := "ceb7a0c8c71c7f110655dde00aa72d295d3f04bcd1970733797b9577dce5c6d5"
    var specs: Array=[]
    if corridor_parts.is_empty():
        specs=[["street-material-preview.glb",m.get("street_sha256","")],["landmarks-provisional.glb",LANDMARK_SHA]]
    else:
        for part in corridor_parts:
            var street_path: String=part["id"].path_join("street-material-preview.glb")
            if part["id"]=="colle-aperto" and m.has("mura_arrival_sha256"):
                if _c04_read(folder.path_join(street_path),part["street"],12*1024*1024).is_empty():
                    return false
                specs.append(["mura-arrival.glb",m.mura_arrival_sha256])
            else:
                specs.append([street_path,part["street"]])
        specs.append(["colle-aperto/landmarks-provisional.glb",LANDMARK_SHA])
        if m.has("departure_sha256"):
            specs.append(["funicolare-bassa.glb",m["departure_sha256"]])
        for layer in ["architecture","lower","terraces","upper","streetscape","grove","gardens"]:
            var key:="viale_%s_sha256" % layer
            if m.has(key):
                specs.append(["viale-%s.glb" % layer,m[key]])
        if m.has("mura_sha256"):
            specs.append(["viale-delle-mura.glb",m["mura_sha256"]])
        for layer in ["ramparts","monuments","join","east","andrea","palazzi","grata","west","promenade","grove0","grove1","grove2","grove3","grove4"]:
            if m.get("mura_layers",{}).has(layer):
                specs.append(["mura-%s.glb" % layer,m.mura_layers[layer]])
        if m.has("panorama_sha256"):
            specs.append(["bergamo-panorama.glb",m["panorama_sha256"]])
            specs.append(["bergamo-terrain.glb",m.get("panorama_terrain_sha256","")])
        if m.has("hills_sha256"):
            specs.append(["west-hills.glb",m["hills_sha256"]])
        if m.has("castle_sha256"):
            specs.append(["san-vigilio-castle.glb",m["castle_sha256"]])
    for spec in specs:
        var bytes:=_c04_read(folder.path_join(str(spec[0])),str(spec[1]),12*1024*1024)
        if bytes.is_empty():
            return false
        var doc:=GLTFDocument.new()
        var gltf_state:=GLTFState.new()
        if doc.append_from_buffer(bytes,"",gltf_state)!=OK:
            return false
        var visual:=doc.generate_scene(gltf_state)
        if not visual is Node3D:
            if visual!=null:
                visual.free()
            return false
        if spec[0] in ["bergamo-panorama.glb", "bergamo-terrain.glb"]:
            visual.set_meta(&"c04_distant_scenery", true)
        if spec[0] == "west-hills.glb":
            for detail in visual.find_children("*", "MeshInstance3D", true, false):
                if detail.name.begins_with("tree_trunk") or detail.name.begins_with("shutter") or detail.name.begins_with("glazing"):
                    detail.visibility_range_end = 210.0
                elif detail.name.begins_with("tree_crown") or detail.name.begins_with("crown_light") or detail.name.begins_with("cypress"):
                    detail.visibility_range_end = 560.0
        add_child(visual)
    return true

func _manifest_digest(path: String) -> String:
    var f:=FileAccess.open(path,FileAccess.READ)
    if f==null or f.get_length()>4*1024*1024:
        return ""
    var hash:=HashingContext.new()
    hash.start(HashingContext.HASH_SHA256)
    hash.update(f.get_buffer(f.get_length()))
    f.close()
    return hash.finish().hex_encode()

func _configure_visual_stream(folder: String,road_manifest: Dictionary,hud: CanvasLayer) -> bool:
    visual_stream=RegionalStream.new()
    add_child(visual_stream)
    var m: Dictionary=visual_stream.configure(folder.path_join("stream"),visual_stream_sha,ride_location=="Colle Aperto")
    var binding: Variant=m.get("ride_binding")
    if not binding is Dictionary or binding.get("road_payload_sha256")!=checksum or m.get("origin_east_north_height")!=road_manifest.get("origin_east_north_height") or m.get("source_member_sha256")!=road_manifest.get("source_member_sha256") or m.get("source_archive_sha256")!=road_manifest.get("source_archive_sha256"):
        return false
    var layers: Variant=binding.get("overlay_manifest_sha256")
    if not layers is Dictionary or layers.is_empty():
        return false
    var present: Dictionary={}
    for row in m["batches"]:
        present[row["layer"]]=true
    if present.size()!=layers.size():
        return false
    for layer in layers:
        if not present.has(layer) or not layer in ["buildings","walls","retaining","terrain"] or (layer=="buildings" and facades_requested) or (layer=="terrain" and not terrain_preview):
            return false
        var actual:=_manifest_digest(folder.path_join(layer).path_join(layer+".json"))
        if actual.is_empty() or actual!=layers[layer]:
            return false
    var expected: Variant=binding.get("pedestrian_manifest_sha256",null)
    if layers.has("terrain"):
        var actual:=_manifest_digest(folder.path_join("pedestrian/pedestrian.json"))
        if (expected==null and not actual.is_empty()) or (expected!=null and actual!=expected):
            return false
    if layers.has("terrain"):
        var terrain_file:=FileAccess.open(folder.path_join("terrain/terrain.json"),FileAccess.READ)
        if terrain_file==null or terrain_file.get_length()>4*1024*1024:
            return false
        var terrain_raw:=terrain_file.get_buffer(terrain_file.get_length())
        terrain_file.close()
        var hash:=HashingContext.new()
        hash.start(HashingContext.HASH_SHA256)
        hash.update(terrain_raw)
        if hash.finish().hex_encode()!=layers["terrain"]:
            return false
        var terrain_manifest=JSON.parse_string(terrain_raw.get_string_from_utf8())
        if not terrain_manifest is Dictionary:
            return false
        stream_expected_buildings=binding.get("terrain_buildings_manifest_sha256",null)
        if terrain_manifest.get("buildings_manifest_sha256",null)!=stream_expected_buildings:
            return false
        if stream_expected_buildings!=null and _manifest_digest(folder.path_join("buildings/buildings.json"))!=stream_expected_buildings:
            return false
    streamed_layers=layers
    stream_expected_pedestrian=expected
    stream_status=Label.new()
    stream_status.position=Vector2(12,12)
    stream_status.mouse_filter=Control.MOUSE_FILTER_IGNORE
    hud.add_child(stream_status)
    return true

func _read_facades(folder: String,road_manifest: Dictionary) -> bool:
    var root:=folder.path_join("facades")
    var mf:=FileAccess.open(root.path_join("manifest.json"),FileAccess.READ)
    if mf==null or mf.get_length()>4*1024*1024:
        return false
    var m=JSON.parse_string(mf.get_as_text())
    mf.close()
    if not m is Dictionary or m.get("kind")!="br01_experimental_facade_collision" or m.get("road_payload_sha256")!=checksum or m.get("source_member_sha256")!=road_manifest.get("source_member_sha256") or m.get("origin_east_north_height")!=road_manifest.get("origin_east_north_height") or m.get("collision_candidate",false)!=true or m.get("production_admitted",true)!=false or m.get("surface_overlap_checked",false)!=true or m.get("chassis_only",false)!=true:
        return false
    facades_visual_sha=str(m.get("buildings_manifest_sha256",""))
    facades_pedestrian_sha=m.get("pedestrian_manifest_sha256",null)
    if facades_visual_sha.length()!=64:
        return false
    var file:=FileAccess.open(root.path_join("mesh.brmesh"),FileAccess.READ)
    if file==null or file.get_length()>MAX_PAYLOAD or file.get_length()!=int(m.get("payload_bytes",-1)):
        return false
    facades_payload=file.get_buffer(file.get_length())
    file.close()
    facades_sha=str(m.get("payload_sha256",""))
    return not facades_payload.is_empty() and facades_sha.length()==64

func _read_terrain_support(folder: String,road_manifest: Dictionary) -> bool:
    var root:=folder.path_join("terrain")
    var mf:=FileAccess.open(root.path_join("terrain.json"),FileAccess.READ)
    if mf==null or mf.get_length()>4*1024*1024:
        return false
    var raw:=mf.get_buffer(mf.get_length())
    mf.close()
    var hash:=HashingContext.new()
    hash.start(HashingContext.HASH_SHA256)
    hash.update(raw)
    if hash.finish().hex_encode()!=terrain_support_sha:
        return false
    var m=JSON.parse_string(raw.get_string_from_utf8())
    if not m is Dictionary or m.get("kind")!="br01_visual_terrain_overlay" or m.get("road_payload_sha256")!=checksum or m.get("origin_east_north_height")!=road_manifest.get("origin_east_north_height") or m.get("source_mosaic_sha256")!="77c910b8f3596eeb6dfc0a923eff0e2d4b14274ed6a3f3b1b111de799a373e6b" or m.get("horizontal_hypothesis")!="numeric_identity_only" or m.get("production_admitted")!=false or m.get("collision_enabled")!=false or m.get("visual_only")!=true or m.get("source_heights_modified")!=false or m.get("vertical_datum_verified")!=false:
        return false
    if m.get("clip_to_scenery_selection")!=true:
        return false
    for layer in ["pedestrian","buildings"]:
        var expected: Variant=m.get(layer+"_manifest_sha256")
        var actual:=_manifest_digest(folder.path_join(layer+"/"+layer+".json"))
        if (expected==null and not actual.is_empty()) or (expected!=null and actual!=expected):
            return false
    var rows: Variant=m.get("parts")
    if not rows is Array or rows.is_empty() or rows.size()>16:
        return false
    var seen: Dictionary={}
    var total:=0
    var tri_count:=0
    for row in rows:
        if not row is Dictionary:
            return false
        var name:=str(row.get("id",""))
        if not name.begins_with("terrain-") or not name.trim_prefix("terrain-").is_valid_int() or seen.has(name):
            return false
        seen[name]=true
        var file:=FileAccess.open(root.path_join(name).path_join("mesh.brmesh"),FileAccess.READ)
        if file==null or file.get_length()>MAX_PAYLOAD or file.get_length()!=int(row.get("payload_bytes",-1)):
            return false
        total+=file.get_length()
        tri_count+=int(row.get("triangle_count",0))
        if total>32*1024*1024 or tri_count>500000 or int(row.get("triangle_count",0))<=0:
            return false
        var data:=file.get_buffer(file.get_length())
        file.close()
        var sha:=str(row.get("payload_sha256",""))
        if data.is_empty() or sha.length()!=64:
            return false
        terrain_support_parts.append({"data":data,"sha":sha})
    return total==int(m.get("payload_bytes",-1))

func _read_support(folder: String,road_manifest: Dictionary) -> bool:
    var root:=folder.path_join("support")
    var mf:=FileAccess.open(root.path_join("manifest.json"),FileAccess.READ)
    if mf==null or mf.get_length()>4*1024*1024:
        return false
    var m=JSON.parse_string(mf.get_as_text())
    mf.close()
    if not m is Dictionary or m.get("kind")!="br01_experimental_pedestrian_support" or m.get("road_payload_sha256")!=checksum or m.get("source_member_sha256")!=road_manifest.get("source_member_sha256") or m.get("origin_east_north_height")!=road_manifest.get("origin_east_north_height") or m.get("collision_candidate",false)!=true or m.get("production_admitted",true)!=false or m.get("surface_overlap_checked",false)!=true:
        return false
    var visual:=FileAccess.open(folder.path_join("pedestrian/pedestrian.json"),FileAccess.READ)
    if visual==null or visual.get_length()>4*1024*1024:
        return false
    var hash:=HashingContext.new()
    hash.start(HashingContext.HASH_SHA256)
    hash.update(visual.get_buffer(visual.get_length()))
    visual.close()
    support_visual_sha=hash.finish().hex_encode()
    if support_visual_sha!=m.get("pedestrian_manifest_sha256"):
        return false
    var file:=FileAccess.open(root.path_join("mesh.brmesh"),FileAccess.READ)
    if file==null or file.get_length()>MAX_PAYLOAD or file.get_length()!=int(m.get("payload_bytes",-1)):
        return false
    support_payload=file.get_buffer(file.get_length())
    file.close()
    support_sha=str(m.get("payload_sha256",""))
    return not support_payload.is_empty() and support_sha.length()==64

func _material(color: Color) -> StandardMaterial3D:
    var mat:=StandardMaterial3D.new()
    mat.albedo_color=color
    mat.roughness=.85
    return mat

func _fail(reason: String) -> void:
    failed=true
    running=false
    if ride_audio!=null:
        ride_audio.suspend()
    set_physics_process(false)
    push_error(reason)
    label.show()
    if ride_hud!=null:
        ride_hud.hide()
    label.text="BASELINE FAULT: "+reason
    _refresh_session_menu()

func session_resume_block_reason() -> String:
    if failed or world==null or not state.get("valid",false):
        return "Native session unavailable."
    if fallen or left_available_surface:
        return "Restart at spawn before riding again."
    if not focused:
        return "Return focus to the game."
    if visual_stream!=null:
        var stats: Dictionary=visual_stream.stats()
        if stats["failed"]:
            return "Scenery payload rejected."
        if int(stats["pending"])>0:
            return "Loading nearby scenery (%d batches pending)."%int(stats["pending"])
    return ""

func _refresh_session_menu() -> void:
    if session_menu==null:
        return
    session_menu.visible=not running or failed
    if not session_menu.visible:
        return
    var blocked:=session_resume_block_reason()
    var title: String=ride_location+" — free ride"
    var message: String="Development preview • temporary motorcycle\nStart or resume the simulation, then use the riding controls."
    if not corridor_parts.is_empty():
        message="Primary corridor • geographic diagnostic\nStart beside Funicolare Bassa and follow the road toward Porta Sant’Agostino."
        if not castle_overlook.is_empty():
            message="Primary corridor • closed-course preview\nRide to the Via al Castello forecourt. The castle paths are on foot."
    elif c04_visual_ready:
        message="C04 continuous-ground diagnostic • provisional scenery\nBuildings and trees have no collision. Terrain heights are unverified."
    if failed:
        title="Session fault"
        message=label.text
    elif fallen:
        title="Motorcycle fallen"
        message="Restart at the original spawn to ride again."
    elif left_available_surface:
        title="End of available road"
        message="Restart at the original spawn. The remaining city is not yet rideable."
    elif not blocked.is_empty():
        message=blocked
    elif int(state.get("tick",0))>0:
        title="Ride paused"
        message="Resume from the current motorcycle state."
    session_menu.show_state(title,message,blocked.is_empty(),not failed and focused and world!=null)

func request_resume() -> void:
    var blocked:=session_resume_block_reason()
    if not blocked.is_empty():
        notice=blocked
        _refresh_session_menu()
        return
    running=true
    notice=""
    _mirror()

func request_pause() -> void:
    running=false
    pending_shift=0
    actuators.clear_transient()
    if state.get("valid",false):
        gear=int(state["gear"])
    metrics.suspend_frames()
    if ride_audio!=null:
        ride_audio.suspend()
    _mirror()

func request_restart() -> void:
    if failed or not focused or world==null:
        return
    if _reset():
        _mirror()

func _reset() -> bool:
    running=false
    gear=0
    clutch=0
    pending_shift=0
    actuators.reset()
    notice=""
    perf_text=""
    metrics.reset()
    if ride_audio!=null:
        ride_audio.reset_audio()
    trip_m=0.0
    accepted_braking=false
    electrical_lamps=0
    kill_enabled=true
    stand_down=false
    fallen=false
    left_available_surface=false
    fallen_ticks=0
    unsupported_ticks=0
    electrics.restart_preview()
    if bike_visual!=null:
        bike_visual.reset_instruments()
    var loaded: bool
    if road_preview:
        loaded=world.load_road_preview(payload,checksum,speed,assist,float(road_spawn[0]),float(road_spawn[1]),float(road_spawn[2]),float(road_spawn[3]),powertrain_candidate,rear_preload_mm/1000.0,candidate_abs,not c04_manifest_sha.is_empty(),keyboard_riding,road_dynamics,response02,physics03,damage)
    else:
        loaded=world.load_ground(payload,checksum,speed,assist)
    if not loaded:
        _fail("Native baseline rejected")
        return false
    if not contact_settings.is_empty() and not world.configure_contact(contact_settings[0],contact_settings[1],contact_settings[2]):
        _fail("Invalid simulated tyre pressure or grip multiplier")
        return false
    if support_requested and not world.load_pedestrian_support(support_payload,support_sha):
        _fail("Native pedestrian support rejected")
        return false
    for part in corridor_parts:
        if part["id"]!=corridor_start and not world.load_terrain_support(part["data"],part["sha"],true):
            _fail("Native corridor part rejected: "+part["id"])
            return false
    for part in terrain_support_parts:
        if not world.load_terrain_support(part["data"],part["sha"]):
            _fail("Native terrain support rejected")
            return false
    if not facades_payload.is_empty() and not world.load_facade_collision(facades_payload,facades_sha):
        _fail("Native facade collision rejected")
        return false
    state=world.snapshot()
    if not state.get("valid",false):
        _fail("Invalid initial snapshot")
        return false
    last_position=state["chassis"]["position"]
    if ride_camera!=null:
        ride_camera.reset()
    return true

func _mirror() -> void:
    if failed or chassis==null or camera==null:
        return
    chassis.position=state["chassis"]["position"]
    chassis.quaternion=state["chassis"]["rotation"]
    for i in range(2):
        wheels[i].position=state["wheels"][i]["position"]
        wheels[i].quaternion=state["wheels"][i]["rotation"]
    if bike_visual!=null:
        bike_visual.update_pose(state)
    if road_preview and presentation_ready:
        ride_camera.update_target(chassis,state,road_spawn)
        if route_guide!=null:
            route_guide.update_pose(chassis.position,chassis.quaternion)
        bike_visual.set_cockpit(ride_camera.mode_name()=="Cockpit")
        bike_visual.update_instruments(state,trip_m)
        ride_hud.set_instruments_visible(external_hud and ride_camera.mode_name()!="Cockpit")
        ride_hud.update_state(state,running,assist,progressive,trip_m,notice+(" | pedestrian support candidate" if support_requested else "")+(" | facade collision candidate" if facades_requested else "")+(" | terrain support candidate" if not terrain_support_parts.is_empty() else ""),terrain_visible,ride_camera.mode_name(),c04_visual_ready,not facades_payload.is_empty(),c04_panorama)
        _refresh_session_menu()
        return
    camera.position=chassis.position+Vector3(-2.8,1.8,3.8)
    camera.look_at(chassis.position)
    var v: Vector3=state["velocity"]
    label.text=((("BR-01 road + unverified visual terrain | " if terrain_visible else "BR-01 road-only prototype | ") if road_preview else "Jolt motorcycle comparison | ")+"%s | tick %d\n"+
        "Lean impulses: %s | synthetic, not calibrated\n"+
        "W throttle | A/D steer | S/X front/rear brake | Q/E shift\n"+
        "C/V clutch | P pause | R reset | F2 clutch mode | F3 metrics\n"+
        "Speed %.1f km/h | lean %.1f deg | RPM %.0f | gear %d | clutch %.0f%%\n"+
        "Clutch: %s | no stall or ignition model\n%s\n%s") % [
        "RUNNING" if running else "PAUSED",state["tick"],"ON" if assist else "OFF",
        v.length()*3.6,rad_to_deg(float(state["lean_rad"])),state["rpm"],state["gear"],100*clutch,
        "progressive" if progressive else "binary",notice,perf_text]

func set_analogue_controls(axes: Vector4,engagement: float) -> bool:
    return keyboard_riding and running and focused and actuators.set_analogue(axes,engagement)

func release_analogue_controls() -> void:
    actuators.clear_analogue()

func _physics_process(_delta: float) -> void:
    if not running or failed or not focused:
        return
    var steer:=float(Input.is_physical_key_pressed(KEY_A))-float(Input.is_physical_key_pressed(KEY_D))
    var throttle:=float(Input.is_physical_key_pressed(KEY_W))
    var front:=float(Input.is_physical_key_pressed(KEY_S))
    var rear:=float(Input.is_physical_key_pressed(KEY_X))
    var next_clutch:=clutch
    if keyboard_riding:
        var pull:=Input.is_physical_key_pressed(KEY_SPACE)
        var retract:=Input.is_physical_key_pressed(KEY_C)
        actuators.advance_road({
            "left":steer>0.0,"right":steer<0.0,"throttle":throttle>0.0,
            "front":front>0.0,"rear":rear>0.0,"fine":Input.is_physical_key_pressed(KEY_SHIFT),
            "engage":Input.is_physical_key_pressed(KEY_V),"disengage":retract,"lever":pull
        },float(ticks)/240.0,state)
        steer=actuators.steer
        throttle=actuators.throttle
        front=actuators.front
        rear=actuators.rear
        next_clutch=actuators.clutch
        if pending_shift!=0:
            if next_clutch==0.0 and clutch==0.0:
                gear=clampi(gear+pending_shift,0,6)
                pending_shift=0
                notice=""
            elif not (pull or retract):
                pending_shift=0
                notice="Pull the clutch before shifting."
        if gear!=int(state["gear"]):
            next_clutch=0.0
    elif gear!=int(state["gear"]):
        next_clutch=0
    else:
        var c:=Input.is_physical_key_pressed(KEY_C)
        var v:=Input.is_physical_key_pressed(KEY_V)
        if c and v:
            v=false
        if progressive:
            next_clutch=clampf(clutch+(float(v)-float(c))*2.0*ticks/240.0,0,1)
        elif c:
            next_clutch=0
        elif v:
            next_clutch=1
    var expected: int=state["tick"]
    var before:=Time.get_ticks_usec()
    var accepted: bool
    if powertrain_candidate:
        var feet:=0
        if Input.is_physical_key_pressed(KEY_F):
            feet|=1
        if Input.is_physical_key_pressed(KEY_G):
            feet|=2
        accepted=world.step_ticks(expected,ticks,steer,throttle,front,rear,gear,next_clutch,not electrics.ack,kill_enabled,Input.is_physical_key_pressed(KEY_Y),stand_down,electrical_lamps,feet)
    else:
        accepted=world.step_ticks(expected,ticks,steer,throttle,front,rear,gear,next_clutch)
    if not accepted:
        _fail("Native step rejected")
        return
    var after:=Time.get_ticks_usec()
    state=world.snapshot()
    var done:=Time.get_ticks_usec()
    if not state.get("chain",true):
        next_clutch=0.
    if not state.get("valid",false) or int(state["tick"])!=expected+ticks or int(state["gear"])!=gear or absf(float(state["clutch"])-next_clutch)>0.000001:
        _fail("Native acceptance mismatch")
        return
    clutch=next_clutch
    accepted_braking=front>0 or rear>0
    metrics.batch(after-before,done-after,ticks)
    var p: Vector3=state["chassis"]["position"]
    trip_m+=p.distance_to(last_position)
    last_position=p
    if powertrain_candidate and float(state.get("thermal_candidate",{}).get("fuel_l",1.0))<=0.0:
        notice="Fuel exhausted; combustion disabled. Reset to refuel."
    if powertrain_candidate:
        var orientation: Quaternion=state["chassis"]["rotation"]
        if (orientation*Vector3.UP).y<.45:
            fallen_ticks+=ticks
        else:
            fallen_ticks=0
        if fallen_ticks>=120:
            fallen=true
            running=false
            notice="Motorcycle fallen. R resets the session."
    if road_preview:
        var both_off:=true
        for wheel in state["wheels"]:
            if not wheel.get("evaluated",false) or wheel.get("contact",false):
                both_off=false
        var velocity: Vector3=state["velocity"]
        if both_off and velocity.y<-.75 and world.support_below(p+Vector3.UP*.1,4.0)==0:
            unsupported_ticks+=ticks
        else:
            unsupported_ticks=0
        if unsupported_ticks>=60:
            running=false
            left_available_surface=true
            notice="Unsupported ground ahead. Reset with R."
        if p.x<road_bounds.position.x-2 or p.x>road_bounds.end.x+2 or p.z<road_bounds.position.z-2 or p.z>road_bounds.end.z+2 or p.y<road_bounds.position.y-2:
            running=false
            left_available_surface=true
            notice="Left available collision geometry. Reset with R."
    elif p.x<0 or p.x>120 or absf(p.z)>6 or p.y<-.5:
        running=false
        notice="Left flat station. Reset with R."
    _mirror()

func _process(delta: float) -> void:
    if response02 and ride_camera!=null and not running:
        ride_camera.end_look(true)
    if visual_stream!=null and not failed and focused and chassis!=null:
        visual_stream.update_focus(Vector2(chassis.position.x,chassis.position.z))
        var streaming: Dictionary=visual_stream.stats()
        stream_status.text="Scenery %d | pending %d | budget gaps %d"%[streaming.resident_batches,streaming.pending,streaming.omitted_by_budget]
        if streaming.failed:
            _fail("Visual stream payload rejected")
            return
    if session_menu!=null and not running and not castle_view:
        _refresh_session_menu()
    if presentation_ready and not failed and ride_camera!=null:
        var glance:=0.0
        if c04_panorama and focused:
            glance=float(Input.is_physical_key_pressed(KEY_LEFT))-float(Input.is_physical_key_pressed(KEY_RIGHT))
        if castle_view:
            present_castle_overlook(glance)
        else:
            ride_camera.present(camera,chassis,wheels,delta,glance)
        if castle_hint!=null:
            var near:=Vector2(chassis.position.x,chassis.position.z).distance_to(castle_arrival)<24.0
            castle_hint.visible=near or castle_view
            if castle_view:
                castle_hint.text="Belvedere • Pedestrian viewpoint   |   F10 return to motorcycle"
            elif near:
                castle_hint.text="Castello di San Vigilio • Stop before the park   |   F10 view from the Belvedere"
        if focused:
            var e: Dictionary=electrics.advance(delta,running and accepted_braking,Input.is_physical_key_pressed(KEY_L))
            electrical_lamps=0
            if e.get("high",false)==true:
                electrical_lamps|=1
            if e.get("left",false)==true:
                electrical_lamps|=2
            if e.get("right",false)==true:
                electrical_lamps|=4
            bike_visual.update_electrics(e)
    if ride_audio!=null:
        ride_audio.present(state,running and focused and not failed and not fallen,ride_camera.mode_name()=="Cockpit")
    if not running or failed or not focused:
        metrics.suspend_frames()
        return
    metrics.frame()
    perf_elapsed+=delta
    if perf_elapsed>=.5:
        perf_elapsed=0
        var r: Dictionary=metrics.report("jolt_bike_comparison")
        perf_text="Frame p95 %.2f ms | native batch p95 %.2f ms | snapshot p95 %.2f ms" % [r["frame"]["p95_ms"],r["native_batch"]["p95_ms"],r["snapshot"]["p95_ms"]]

func present_castle_overlook(glance: float) -> void:
    var p: Array=castle_overlook["position"]
    var t: Array=castle_overlook["target"]
    camera.position=Vector3(p[0],p[1],p[2])
    camera.look_at(Vector3(t[0],t[1],t[2]),Vector3.UP)
    camera.rotate(Vector3.UP,deg_to_rad(52.0)*glance)
    camera.fov=65.0

func _input(event: InputEvent) -> void:
    if response02 and running and focused and ride_camera!=null and event is InputEventMouse:
        ride_camera.mouse_look(event)

func _exit_tree() -> void:
    if response02 and ride_camera!=null:
        ride_camera.end_look(true)

func _unhandled_key_input(event: InputEvent) -> void:
    if failed or world==null or not focused or not (event is InputEventKey) or event.echo:
        return
    if event.physical_keycode==KEY_F10 and event.pressed and castle_hint!=null:
        var near:=Vector2(chassis.position.x,chassis.position.z).distance_to(castle_arrival)<24.0
        var parked: Vector3=state["velocity"]
        if castle_view or (near and parked.length()<.10):
            castle_view=not castle_view
            running=false
            session_menu.visible=not castle_view
            ride_camera.reset()
        return
    if castle_view:
        return
    if presentation_ready and event.physical_keycode==KEY_K:
        if event.pressed:
            set_pressed_msec=Time.get_ticks_msec()
        elif set_pressed_msec>=0:
            if Time.get_ticks_msec()-set_pressed_msec>=2000:
                bike_visual.instrument_reset(trip_m)
            else:
                bike_visual.instrument_short_set()
            set_pressed_msec=-1
            _mirror()
        return
    if presentation_ready and event.physical_keycode==KEY_M:
        if event.pressed:
            mod_pressed_msec=Time.get_ticks_msec()
        elif mod_pressed_msec>=0:
            if Time.get_ticks_msec()-mod_pressed_msec>=2000:
                bike_visual.instrument_long_mod()
            else:
                bike_visual.instrument_mode()
            mod_pressed_msec=-1
            _mirror()
        return
    if not event.pressed:
        return
    match event.physical_keycode:
        KEY_P:
            if running:
                request_pause()
            else:
                request_resume()
        KEY_TAB:
            if presentation_ready:
                ride_camera.cycle()
        KEY_H:
            if presentation_ready:
                ride_hud.toggle_help()
        KEY_F4:
            if presentation_ready:
                external_hud=not external_hud
        KEY_F5:
            if route_guide!=null:
                route_guide.visible=not route_guide.visible
        KEY_F6:
            if ride_audio!=null:
                notice="Audio muted" if ride_audio.toggle_mute() else "Audio enabled"
        KEY_F7:
            if road_appearance!=null:
                surface_diagnostic=not surface_diagnostic
                road_appearance.apply(road_instance,surface_diagnostic)
                notice="Pavement evidence: green paved, brown unpaved, violet unknown" if surface_diagnostic else "Provisional road appearance"
        KEY_F8:
            if roadside!=null:
                roadside_evidence=not roadside_evidence
                roadside.show_evidence(roadside_evidence)
                notice="Roadside source points: %d; visual proxies: %d"%[roadside.point_count,roadside.proxy_count]
        KEY_I:
            if presentation_ready and not running:
                electrics.restart_preview()
        KEY_O:
            if powertrain_candidate:
                kill_enabled=not kill_enabled
                notice="Engine stop switch: RUN" if kill_enabled else "Engine stop switch: OFF"
        KEY_T:
            if powertrain_candidate:
                var velocity: Vector3=state["velocity"]
                if stand_down or velocity.length()<0.5:
                    stand_down=not stand_down
                    notice="Side stand down" if stand_down else "Side stand up"
                else:
                    notice="Stop before lowering side stand."
        KEY_Z:
            if presentation_ready:
                electrics.select_direction(-1)
        KEY_B:
            if presentation_ready:
                electrics.select_direction(1)
        KEY_J:
            if presentation_ready:
                electrics.toggle_hazard()
        KEY_U:
            if presentation_ready and not electrics.ack:
                electrics.high_beam=not electrics.high_beam
        KEY_ESCAPE:
            if road_preview:
                request_pause()
        KEY_R:
            request_restart()
        KEY_Q,KEY_E:
            var change:=1 if event.physical_keycode==KEY_E else -1
            if running and clutch==0 and gear==int(state["gear"]):
                gear=clampi(gear+change,0,6)
                notice=""
            elif keyboard_riding and running and pending_shift==0 and (Input.is_physical_key_pressed(KEY_SPACE) or Input.is_physical_key_pressed(KEY_C)):
                pending_shift=change
                notice="Shift queued while the clutch disengages"
            else:
                notice="Shift requires running, clutch disengaged, no pending shift."
        KEY_F2:
            if keyboard_riding:
                notice="Keyboard clutch: C disengage, V engage, Space hold lever"
            elif not running and clutch==0 and gear==int(state["gear"]):
                progressive=not progressive
                notice=""
            else:
                notice="Pause and disengage clutch before changing mode."
        KEY_F3:
            var path:="user://jolt-bike-%d-%d.json" % [int(Time.get_unix_time_from_system()),Time.get_ticks_usec()]
            notice="Saved "+path if metrics.save("jolt_bike_comparison",path) else "Receipt write failed"
    _mirror()

func _notification(what: int) -> void:
    if what==NOTIFICATION_APPLICATION_FOCUS_OUT or what==NOTIFICATION_APPLICATION_PAUSED:
        focused=false
        if response02 and ride_camera!=null:
            ride_camera.end_look(true)
        pending_shift=0
        actuators.clear_transient()
        if ride_audio!=null:
            ride_audio.suspend()
        set_pressed_msec=-1
        mod_pressed_msec=-1
        running=false
        metrics.suspend_frames()
        if state.get("valid",false):
            gear=int(state["gear"])
            notice="Focus lost; pending shift cancelled."
            _mirror()
    elif what==NOTIFICATION_APPLICATION_FOCUS_IN or what==NOTIFICATION_APPLICATION_RESUMED:
        focused=true
