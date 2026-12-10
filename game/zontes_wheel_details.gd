# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Original visual-only candidate. The earlier U parts list confirms 60
# teeth; radii, thickness, slot duty cycle and axle offsets are provisional.
const TEETH := 60
const SECTORS := TEETH*4
const RADII := [.055,.061,.073,.079]
const THICKNESS := .0015
const AXIAL_OFFSET := .053

static func _filled(sector: int,band: int) -> bool:
    return band>=0 and band<3 and (band!=1 or posmod(sector,4)<2)

static func _id(sector: int,radial: int,top: bool) -> int:
    return (posmod(sector,SECTORS)*4+radial)*2+int(top)

static func _quad(st: SurfaceTool,a: int,b: int,c: int,d: int) -> void:
    for index in [a,b,c,a,c,d]:
        st.add_index(index)

static func _wall(st: SurfaceTool,a: int,b: int) -> void:
    # Top IDs are odd; their corresponding bottom IDs are one less.
    _quad(st,b,a,a-1,b-1)

static func tone_ring() -> ArrayMesh:
    var st:=SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    for i in range(SECTORS):
        var angle:=TAU*float(i)/SECTORS
        for radius in RADII:
            for sign_value in [-1.0,1.0]:
                st.add_vertex(Vector3(float(radius)*cos(angle),float(sign_value)*THICKNESS*.5,float(radius)*sin(angle)))
    # An indexed polar grid with actual empty through-slots, not painted
    # holes or stacked rectangles. Only exposed boundaries get side walls.
    for i in range(SECTORS):
        for j in range(3):
            if not _filled(i,j):
                continue
            var a:=_id(i,j,true)
            var b:=_id(i,j+1,true)
            var c:=_id(i+1,j+1,true)
            var d:=_id(i+1,j,true)
            _quad(st,a,b,c,d)
            _quad(st,d-1,c-1,b-1,a-1)
            if not _filled(i-1,j):
                _wall(st,a,b)
            if not _filled(i,j+1):
                _wall(st,b,c)
            if not _filled(i+1,j):
                _wall(st,c,d)
            if not _filled(i,j-1):
                _wall(st,d,a)
    st.generate_normals()
    return st.commit()

static func _cylinder(parent: Node3D,label: String,radius: float,height: float,y: float,material: Material) -> void:
    var mesh:=CylinderMesh.new()
    mesh.top_radius=radius
    mesh.bottom_radius=radius
    mesh.height=height
    mesh.radial_segments=48
    mesh.rings=1
    var node:=MeshInstance3D.new()
    node.name=label
    node.mesh=mesh
    node.material_override=material
    parent.add_child(node)
    node.position.y=y

static func populate(wheel: Node3D,black: Material,metal: Material) -> void:
    # Stepped hub/axle-cap envelopes replace the undifferentiated cylinder.
    # No bearing, collision or mechanical dimensions are admitted.
    _cylinder(wheel,"CandidateHub",.056,.080,0.0,black)
    _cylinder(wheel,"CandidateHubFlangeLeft",.060,.008,.040,black)
    _cylinder(wheel,"CandidateHubFlangeRight",.060,.008,-.040,black)
    _cylinder(wheel,"CandidateAxleCapLeft",.017,.012,.046,metal)
    _cylinder(wheel,"CandidateAxleCapRight",.017,.012,-.046,metal)
    var ring:=MeshInstance3D.new()
    ring.name="CandidateABSToneRing"
    ring.mesh=tone_ring()
    ring.material_override=metal
    wheel.add_child(ring)
    ring.position.y=AXIAL_OFFSET
