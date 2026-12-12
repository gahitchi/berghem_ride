# SPDX-License-Identifier: GPL-3.0-only
"""C04 visual street batch and named spawn survey, no physical admission.
Use already qualified exact geometry; no mesh welding, smoothing or new
terrain solver. All appearance and scenery sizes remain diagnostic.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
import math
from pathlib import Path
import struct
import numpy as np
import shapely
from shapely.geometry import Point, Polygon, LineString, box, shape
from shapely.strtree import STRtree
import trimesh

ORIGIN=(551120.,5061740.,360.)
CORE=box(551120,5061520,551340,5061740)
GROUND='f82edc60873827a572640c65d0a113ed5f8d51d4854f84bb9ac35ff61eca0905'
PAVED='029a4858965dcf7a75301633e853002ee8e2be34efe422a0913ced049775cb77'
PAVED_META='f697ba2f51af495e24f63a0ea98145e75e196c3a83711bfbf4c57c5c7532135f'
BASE='fdb6355fa84614f57ff50788804d2b1cc0ac7f8a12bb1ca3df273542abf70b2f'
DBGT='5ae1b34bd726b2ce425257888d5db3bf533be296c90909f2ed72f29b8bf37eb0'
OSM='16945f774ed1576e22886921f4bfa3a3dd22cad9d883497ec4d904250da582a6'
COLORS={'road':(.21,.22,.23,1),'pedestrian':(.53,.48,.41,1),'conflict':(.48,.40,.30,1),'unclassified':(.40,.43,.32,1),'tree_trunk':(.30,.21,.13,1),'tree_crown':(.15,.28,.10,1),'wall_evidence':(.54,.51,.44,1)}

def sha(raw):return hashlib.sha256(raw).hexdigest()
def pinned(path,expected,limit):
    if not path.is_file() or path.stat().st_size>limit:raise ValueError('input size '+str(path))
    raw=path.read_bytes()
    if sha(raw)!=expected:raise ValueError('input digest '+str(path))
    return raw

def mesh(path,pin,nv,nt):
    raw=pinned(path,pin,4*1024*1024)
    magic,ver,adm,v,t,*meta=struct.unpack_from('<8sIIII9d',raw)
    if (magic,ver,adm,v,t,tuple(meta[:3]))!=(b'BRMESH01',2,0,nv,nt,ORIGIN) or len(raw)!=96+nv*16+nt*20:raise ValueError('mesh identity')
    verts=np.frombuffer(raw,dtype=[('p','<f4',(3,)),('k','<u4')],offset=96,count=nv)['p'].copy()
    faces=np.frombuffer(raw,dtype='<u4',offset=96+16*nv,count=nt*5).reshape(-1,5).copy()
    if not np.isfinite(verts).all() or faces[:,:3].max()>=nv:raise ValueError('mesh geometry')
    return verts,faces

def material(name):
    return trimesh.visual.material.PBRMaterial(name=name,baseColorFactor=COLORS[name],metallicFactor=0,roughnessFactor=.94,doubleSided=True)

def attach(scene,name,v,f,mat):
    obj=trimesh.Trimesh(vertices=v,faces=f,process=False,visual=trimesh.visual.TextureVisuals(material=material(mat)))
    scene.add_geometry(obj,node_name=name,geom_name=name)
    return obj

def to_en(v):
    a=np.asarray(v,dtype=np.float64).copy();a[:,0]+=ORIGIN[0];a[:,2]=ORIGIN[1]-a[:,2];a[:,1]+=ORIGIN[2];return a

def index(v,faces):
    a=to_en(v);tris=a[faces];polys=[Polygon(t[:,[0,2]]) for t in tris];tree=STRtree(polys)
    def height(p):
        heights=[]
        for i in tree.query(p,predicate='covered_by'):
            x,y,z=tris[int(i)]
            mat=[[y[0]-x[0],z[0]-x[0]],[y[2]-x[2],z[2]-x[2]]]
            u,w=np.linalg.solve(mat,[p.x-x[0],p.y-x[2]])
            heights.append(float(x[1]+u*(y[1]-x[1])+w*(z[1]-x[1])))
        if not heights or max(heights)-min(heights)>.001:return None
        return min(heights)
    return polys,height

def features(path,layer):
    import fiona

    with fiona.open(path,layer=layer) as ds:
        if ds.crs.to_epsg()!=7791:raise ValueError('reference CRS')
        rows=list(ds.filter(bbox=CORE.bounds))
        if len(rows)>2048:raise ValueError('feature budget')
        return [(shape(f.geometry),dict(f.properties)) for f in rows]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('ground',type=Path);p.add_argument('paved',type=Path);p.add_argument('baseline',type=Path);p.add_argument('reference',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    v,f=mesh(a.ground/'mesh.brmesh',GROUND,23803,47090);pv,pf=mesh(a.paved/'mesh.brmesh',PAVED,1795,2241)
    pm=json.loads(pinned(a.paved/'manifest.json',PAVED_META,4*1024*1024));cells=pm['cells'];pclass=np.array([cells[int(i)]['classification'] for i in pf[:,4]])
    if pm['production_admitted'] or pm['payload_sha256']!=PAVED or set(pclass)!= {'road','pedestrian','conflict'}:raise ValueError('paved classification')
    labels=np.full(len(f),'unclassified',dtype='<U16');valid=f[:,4]!=0xffffffff
    if f[valid,4].max()>=len(pf):raise ValueError('invalid original triangle link')
    labels[valid]=pclass[f[valid,4]]
    raw=pinned(a.baseline/'ground-and-survey-masses.glb',BASE,8*1024*1024)
    scene=trimesh.load(io.BytesIO(raw),file_type='glb',force='scene',process=False)
    old=scene.geometry['C04_ground']
    if not np.array_equal(old.vertices,v) or not np.array_equal(old.faces,f[:,:3]):raise ValueError('baseline ground mismatch')
    scene.delete_geometry('C04_ground')
    ground_parts={}
    for k in ('road','pedestrian','conflict','unclassified'):
        mask=labels==k;faces=f[mask,:3];ids,inv=np.unique(faces,return_inverse=True);indices=inv.reshape(-1,3)
        name='Ground_'+k;attach(scene,name,v[ids],indices,k);ground_parts[name]=(v[ids],indices)
    if sum(len(t) for _,t in ground_parts.values())!=len(f):raise ValueError('ground partition')
    d=a.reference/'dbgt-reference.gpkg';o=a.reference/'osm-reference.gpkg'
    pinned(d,DBGT,8*1024*1024);pinned(o,OSM,4*1024*1024)
    pp,ph=index(pv,pf[:,:3]);_,gh=index(v,f[:,:3]);paved=shapely.union_all(pp);road=shapely.union_all([g for g,k in zip(pp,pclass) if k=='road'])
    # Use every original source volume for exclusion, including elevated
    # ones (conservative for a decorative tree, not building collision).
    buildings=shapely.union_all([shapely.force_2d(g) for g,_ in features(d,'dbgt_UN_VOL')])
    # Do not place proxies on the two missing OSM landmark footprints.
    # Use only for an exclusion check; preserve ODbL attribution separately.
    landmarks=[g for g,r in features(o,'osm_buildings') if r['osm_id'] in (32708443,79172234)]
    if len(landmarks)!=2:raise ValueError('missing exclusion landmarks')
    structures=shapely.union_all([buildings,*landmarks])
    forbidden=shapely.union_all([paved,structures])
    tree_rows=[];trunks=[];crowns=[]
    for g,r in features(d,'dbgt_ALBERO'):
        if g.geom_type!='Point' or not g.has_z:raise ValueError('tree point geometry')
        e,n,z=g.coords[0];point=Point(e,n);y=gh(point);reason=None
        if not CORE.covers(point):reason='outside_core'
        elif forbidden.distance(point)<.35:reason='paved_or_building_clearance'
        elif y is None:reason='unresolved_ground'
        elif abs(y-z)>1.:reason='source_ground_height_disagreement'
        row={'fid':r['source_fid'],'source_xyz':[e,n,z],'candidate_ground_z':y,'status':reason or 'proxy','source_geometry_sha256':r['geometry_sha256']};tree_rows.append(row)
        if reason:continue
        x=e-ORIGIN[0];south=ORIGIN[1]-n;local_y=y-ORIGIN[2]
        # Fixed, disclosed proxy dimensions: unknown species/height. Keep XY
        # at surveyed trunk, base at the diagnostic ground, record delta.
        trunk=trimesh.creation.cylinder(radius=.15,height=3.,sections=8)
        trunk.apply_transform(trimesh.transformations.rotation_matrix(-math.pi/2,[1,0,0]));trunk.apply_translation([x,local_y+1.5,south]);trunks.append(trunk)
        crown=trimesh.creation.icosphere(subdivisions=1,radius=1.);crown.apply_scale([2.0,2.4,2.0]);crown.apply_translation([x,local_y+4.0,south]);crowns.append(crown)
    for name,parts in [('tree_trunk',trunks),('tree_crown',crowns)]:
        if parts:
            m=trimesh.util.concatenate(parts);attach(scene,name,m.vertices,m.faces,name)
    # Keep surveyed wall surfaces in a separate reference file; source Z is
    # preserved but missing top/base semantics prevent a vertical extrusion.
    walls=[];wall_scene=trimesh.Scene();wcount=0
    for g,r in features(d,'dbgt_MU_DIV_MU_DIV_SUP'):
        vv=[];ff=[];area=0.
        for poly in (g.geoms if g.geom_type=='MultiPolygon' else [g]):
            xy=shapely.force_2d(poly);coords={}
            for ring in [poly.exterior,*poly.interiors]:
                for E,N,Z in ring.coords:
                    if (E,N) in coords and coords[E,N]!=Z:raise ValueError('multilevel wall surface')
                    coords[E,N]=Z
            for tri in shapely.constrained_delaunay_triangles(xy).geoms:
                pts=np.array([(E,N,coords[E,N]) for E,N in list(tri.exterior.coords)[:3]])
                u=pts[1]-pts[0];w=pts[2]-pts[0];mat=np.column_stack([u[:2],w[:2]])
                if abs(np.linalg.det(mat))<1e-12:raise ValueError('wall triangle')
                clipped=tri.intersection(CORE)
                polys=[clipped] if clipped.geom_type=='Polygon' else list(clipped.geoms) if clipped.geom_type in ('MultiPolygon','GeometryCollection') else []
                for c in polys:
                    if c.geom_type!='Polygon' or c.area<=0:continue
                    for t in shapely.constrained_delaunay_triangles(c).geoms:
                        j=len(vv);xyz=[]
                        for E,N in list(t.exterior.coords)[:3]:
                            q=np.linalg.solve(mat,[E-pts[0,0],N-pts[0,1]]);Z=pts[0,2]+q[0]*u[2]+q[1]*w[2]
                            xyz.append([E-ORIGIN[0],Z-ORIGIN[2],ORIGIN[1]-N])
                        if np.cross(np.subtract(xyz[1],xyz[0]),np.subtract(xyz[2],xyz[0]))[1]<0:xyz[1],xyz[2]=xyz[2],xyz[1]
                        vv.extend(xyz);ff.append((j,j+1,j+2));area+=t.area
        if not ff:continue
        fid=r['source_fid'];attach(wall_scene,'Wall_source_'+str(fid),np.asarray(vv),np.asarray(ff),'wall_evidence');wcount+=len(ff)
        walls.append({'fid':fid,'source_geometry_sha256':r['geometry_sha256'],'triangles':len(ff),'projected_area_m2':area,'extrusion_inferred':False})
    # Spawn: actual named east approach, before entering junction. One
    # straight 12 m departure segment with a right-side lane offset. Scan
    # candidate locations closest to junction, retain entire buffered road
    # footprint and sample longitudinal/cross slope. No traffic/access claim.
    way=[(g,r) for g,r in features(o,'osm_roads') if r['osm_id']==80903337]
    if len(way)!=1:raise ValueError('named approach missing')
    line,prop=way[0];tags=json.loads(prop['tags_json'])
    if tags.get('name')!='Largo Colle Aperto' or tags.get('lanes')!='2' or line.geom_type!='LineString':raise ValueError('named approach identity')
    start,end=np.array(line.coords[0]),np.array(line.coords[-1]);heading=(end-start)/np.linalg.norm(end-start)
    if heading[0]>=0 or heading[1]<=0 or line.hausdorff_distance(LineString([start,end]))>.05:raise ValueError('unexpected approach shape')
    right=np.array([heading[1],-heading[0]]);candidates=[]
    for offset in (1.5,1.25,1.):
        for distance in np.arange(16.,35.,.5):
            rear=end-heading*distance+right*offset;front=rear+heading*13.355
            corridor=LineString([rear-heading*.6,front]).buffer(.65,cap_style=1)
            if not CORE.covers(corridor) or not road.covers(corridor) or structures.intersects(corridor):continue
            heights=[[ph(Point(rear+heading*s+right*l)) for l in (-.6,0,.6)] for s in np.linspace(0,13.355,55)]
            if any(z is None for r0 in heights for z in r0):continue
            z=np.asarray(heights);grades=np.abs(np.diff(z,axis=0))/(13.355/54);cross=np.abs(z[:,2]-z[:,0])/1.2
            if grades.max()>.15 or cross.max()>.12:continue
            candidates.append((distance,abs(offset-1.5),rear,z,grades,cross,offset))
    if not candidates:raise ValueError('no supported named spawn corridor')
    dist,_,rear,z,grades,cross,offset=min(candidates,key=lambda x:(x[0],x[1]));front=rear+heading*1.355
    spawn={'scope':'named_approach_geometric_spawn_candidate','osm_way':80903337,'name':tags['name'],'rear_east_north':rear.tolist(),'front_east_north':front.tolist(),'local_spawn_xz_heading':[float(rear[0]-ORIGIN[0]),float(ORIGIN[1]-rear[1]),float(heading[0]),float(-heading[1])],'rear_paved_z':float(z[0,1]),'front_paved_z':ph(Point(front)),'lane_offset_m':offset,'distance_before_junction_m':dist,'departure_length_m':12.,'corridor_half_width_m':.65,'height_samples':int(z.size),'max_longitudinal_grade':float(grades.max()),'max_cross_grade':float(cross.max()),'candidate_count':len(candidates),'native_verified':False,'traffic_or_access_verified':False,'production_admitted':False}
    # Round-trip all ground subsets to establish appearance-only changes.
    blob=trimesh.exchange.gltf.export_glb(scene,include_normals=True);reloaded=trimesh.load(io.BytesIO(blob),file_type='glb',force='scene',process=False)
    for name,(verts,faces) in ground_parts.items():
        m=reloaded.geometry[name]
        if not np.array_equal(m.vertices,verts) or not np.array_equal(m.faces,faces):raise ValueError('ground roundtrip '+name)
    if len(blob)>12*1024*1024:raise ValueError('preview budget')
    wall_blob=trimesh.exchange.gltf.export_glb(wall_scene,include_normals=True)
    wall_reloaded=trimesh.load(io.BytesIO(wall_blob),file_type='glb',force='scene',process=False)
    if len(wall_blob)>2*1024*1024 or sum(len(m.faces) for m in wall_reloaded.geometry.values())!=wcount:
        raise ValueError('wall evidence roundtrip')
    a.output.mkdir(parents=True,exist_ok=False)
    (a.output/'street-material-preview.glb').write_bytes(blob);(a.output/'survey-wall-surfaces.glb').write_bytes(wall_blob)
    report={'scope':'c04_street_appearance_and_spawn_diagnostic','origin':ORIGIN,'ground_sha256':GROUND,'paved_sha256':PAVED,'baseline_sha256':BASE,'dbgt_reference_sha256':DBGT,'osm_reference_sha256':OSM,'ground_triangle_counts':dict(Counter(labels.tolist())),'ground_geometry_roundtrip_exact':True,'tree_counts':dict(Counter(r['status'] for r in tree_rows)),'tree_proxy_dimensions_m':{'trunk_radius':.15,'trunk_height':3.,'crown_radii':[2.,2.4,2.]},'tree_records':tree_rows,'wall_source_surfaces':walls,'wall_triangles':wcount,'spawn':spawn,'street_glb_sha256':sha(blob),'wall_glb_sha256':sha(wall_blob),'materials_calibrated':False,'road_markings_inferred':False,'vertical_datum_verified':False,'collision_enabled':False,'production_admitted':False,'attribution':['Regione Lombardia DBGT, CC BY 4.0','© OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright (named spawn and landmark exclusion)']}
    (a.output/'receipt.json').write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='tree_records'},indent=2,allow_nan=False))
if __name__=='__main__':main()
