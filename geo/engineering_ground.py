# SPDX-License-Identifier: GPL-3.0-only
"""Dimensioned synthetic mechanical-development stations, not a rideable city.

One diagnostic v2 mesh, separate stations with explicit spawn and bounds.
Surface tags distinguish synthetic zones; no grip coefficient is assigned.
"""
import argparse
import json
import math
from pathlib import Path
from geo.world_mesh import Mesh,encode,decode,sha256,publish,EXTENDED_VERSION

MAT_A=1
MAT_B=2
class Builder:
    def __init__(self):
        self.vertices=[];self.triangles=[];self.lookup={};self.stations=[]
    def vertex(self,p):
        p=tuple(float(v) for v in p)
        if p not in self.lookup:
            key=len(self.vertices);self.lookup[p]=key;self.vertices.append((*p,key))
        return self.lookup[p]
    def face(self,a,b,c,material,zone):
        ids=[self.vertex(p) for p in (a,b,c)]
        self.triangles.append((*ids,material,zone))
    def quad(self,a,b,c,d,material,zone):
        self.face(a,b,c,material,zone);self.face(a,c,d,material,zone)
    def strip(self,x,z,width,profile,zone,material=MAT_A,bank=0.):
        # Ordered longitudinal cross-sections; repeated X with different heights
        # deliberately produces an outward-facing vertical step.
        def section(s,h):
            return ((x+s,h-bank*width/2,z-width/2),(x+s,h+bank*width/2,z+width/2))
        for (s,h),(t,k) in zip(profile,profile[1:]):
            a,b=section(s,h);d,c=section(t,k)
            if s>t or (s==t and h==k):raise ValueError("invalid strip profile")
            self.quad(a,b,c,d,material,zone)
    def station(self,name,zone,bounds,spawn,**parameters):
        self.stations.append(dict(name=name,zone=zone,bounds_xz=bounds,
            spawn_axle_reference_xyz=spawn,heading="+X",**parameters))

def build():
    b=Builder()
    # Stations are separated by gaps, not secretly connected by a base plane.
    b.strip(0,0,12,[(0,0),(120,0)],1)
    b.station("flat_straight",1,[0,-6,120,6],[10,0,0],length_m=120,width_m=12)
    # Constant-radius flat annulus, centered (35,45), width 8 m.
    cx,cz=35.,45.;ri,ro=21.,29.;n=256
    def circle(r,i):
        angle=2*math.pi*(i%n)/n
        return (cx+r*math.cos(angle),0.,cz+r*math.sin(angle))
    for i in range(n):
        # Inner then outer in the correct outward (+Y) winding.
        b.quad(circle(ri,i),circle(ri,i+1),circle(ro,i+1),circle(ro,i),MAT_A,2)
    b.station("constant_radius",2,[cx-ro,cz-ro,cx+ro,cz+ro],[cx,0,cz-25],
        center_xz=[cx,cz],nominal_radius_m=25,width_m=8,segments=n,
        polygon_radial_sagitta_m=ro*(1-math.cos(math.pi/n)))
    for i,grade in enumerate((.05,.10,.15)):
        z=90.+i*14;zone=3+i
        # 10 m entry, 40 m constant grade, 10 m elevated exit.
        b.strip(0,z,8,[(0,0),(10,0),(50,40*grade),(60,40*grade)],zone)
        b.station(f"slope_{int(grade*100)}pct",zone,[0,z-4,60,z+4],[5,0,z],
            grade=grade,incline_length_m=40,entry_m=10,exit_m=10)
    z=140.
    bank=math.tan(math.radians(10))
    b.strip(0,z,8,[(0,0),(60,0)],6,bank=bank)
    b.station("banked_straight",6,[0,z-4,60,z+4],[10,0,z],
        bank_angle_deg=10,width_m=8,length_m=60)
    # Both surfaces share exactly the centerline vertices. Distinct tags only.
    z=158.
    b.strip(0,z-2,4,[(0,0),(60,0)],7,MAT_A)
    b.strip(0,z+2,4,[(0,0),(60,0)],8,MAT_B)
    b.station("split_surface",7,[0,z-4,60,z+4],[10,0,z],
        other_zone=8,width_m=8,length_m=60,material_ids=[MAT_A,MAT_B],
        grip_difference_implemented=False)
    # A true 100 mm step with vertical approach and departure faces.
    z=176.
    b.strip(0,z,8,[(0,0),(20,0),(20,.1),(30,.1),(30,0),(50,0)],9)
    b.station("curb_step",9,[0,z-4,50,z+4],[10,0,z],
        step_height_m=.1,raised_length_m=10,approach_x_m=20,departure_x_m=30,
        vertical_faces=True)
    # Raised cosine bump, 80 mm high and 2 m long, sampled every 50 mm.
    z=194.;segments=40
    profile=[(0.,0.)]+[(20+2*i/segments,.04*(1-math.cos(2*math.pi*i/segments))) for i in range(segments+1)]+[(50.,0.)]
    b.strip(0,z,8,profile,10)
    b.station("cosine_bump",10,[0,z-4,50,z+4],[10,0,z],
        bump_height_m=.08,bump_length_m=2,segments=segments,profile="raised_cosine")
    mesh=Mesh((0.,0.,0.),tuple(b.vertices),tuple(b.triangles),EXTENDED_VERSION)
    payload=encode(mesh);decoded=decode(payload)
    report=dict(schema_version=1,tile_id="synthetic-engineering-ground-v1",mesh_version=2,
        source_frame="synthetic_local_SI",source_units="metres",vertical_datum="not_geographic",
        origin_east_north_height=[0.,0.,0.],coordinate_axes="X forward/east, Y up, Z right/south",
        source_identity_verified=False,synthetic_geometry=True,diagnostic_geometry=True,
        production_admitted=False,world_compiler_admitted=False,geographic_accuracy_verified=False,
        stations=b.stations,station_connectivity="separate_spawnable_stations_no_connectors",
        vertex_count=len(mesh.vertices),triangle_count=len(mesh.triangles),
        payload_sha256=sha256(payload),payload_bytes=len(payload),
        triangle_source_key="synthetic_zone_id",
        material_table={"1":"synthetic_surface_A","2":"synthetic_surface_B"},
        calibrated_friction=False,contact_model="unassigned",
        max_local_quantization_error_m=max(abs(a[i]-q[i]) for a,q in zip(mesh.vertices,decoded.vertices) for i in range(3)),
        planned_qualification=["straight rolling","circle lean/steer","constant grade","banked surface",
            "split surface after tire model","vertical step contact","bump suspension response"])
    return payload,report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    payload,report=build()
    publish(a.output,payload,report)
    print(json.dumps(report,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
