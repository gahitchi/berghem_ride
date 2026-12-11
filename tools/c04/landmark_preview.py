# SPDX-License-Identifier: GPL-3.0-only
"""Source-separated landmark massing. Estimates, not surveyed or collision assets."""
import argparse, hashlib, io, json, math, struct
from pathlib import Path
import fiona
import numpy as np
import shapely
from shapely.geometry import Point, Polygon, box, shape, LineString
from shapely.affinity import affine_transform
from shapely.ops import polygonize, nearest_points
from shapely.strtree import STRtree
import trimesh
OSM_SHA='16945f774ed1576e22886921f4bfa3a3dd22cad9d883497ec4d904250da582a6'
PAVED_SHA='029a4858965dcf7a75301633e853002ee8e2be34efe422a0913ced049775cb77'
ORIGIN=(551120.,5061740.,360.)
ATTR='© OpenStreetMap contributors (ODbL 1.0), https://www.openstreetmap.org/copyright. Derived diagnostic landmark geometry, separately distributed; photo-informed dimensions are estimates.'
COLORS={'stone':(.57,.53,.45,1.),'arch':(.42,.39,.33,1.),'roof':(.47,.22,.11,1.),'plaster':(.82,.73,.56,1.),'dark':(.085,.075,.065,1.),'shutter':(.16,.29,.19,1.),'glass':(.25,.33,.32,1.)}
def digest(data):return hashlib.sha256(data).hexdigest()
def get_rows(path,layer,ids):
    with fiona.open(path,layer=layer) as ds:
        if ds.crs.to_epsg()!=7791:raise ValueError('OSM frame')
        rows={}
        for f in ds:
            i=f['properties']['osm_id']
            if i in ids:
                if i in rows:raise ValueError('duplicate OSM feature')
                rows[i]=(shape(f.geometry),json.loads(f['properties']['tags_json']))
    if set(rows)!=set(ids):raise ValueError('missing OSM feature')
    return rows

def paved_reader(path):
    if path.stat().st_size!=73636:raise ValueError('paved size')
    raw=path.read_bytes()
    if digest(raw)!=PAVED_SHA:raise ValueError('paved hash')
    magic,ver,adm,nv,nt,*o=struct.unpack_from('<8sIIII9d',raw)
    if (magic,ver,adm,nv,nt,tuple(o[:3]))!=(b'BRMESH01',2,0,1795,2241,ORIGIN) or len(raw)!=96+nv*16+nt*20:raise ValueError('paved identity')
    v=np.frombuffer(raw,dtype=[('p','<f4',(3,)),('k','<u4')],offset=96,count=nv)['p'].astype(float)
    f=np.frombuffer(raw,dtype='<u4',offset=96+16*nv,count=nt*5).reshape(-1,5)[:,:3]
    v[:,0]+=o[0];v[:,2]=o[1]-v[:,2];v[:,1]+=o[2]
    polys=[Polygon(v[t][:,[0,2]]) for t in f];tree=STRtree(polys)
    def height(p):
        j=int(tree.nearest(p));q=nearest_points(polys[j],p)[0];a,b,c=v[f[j]]
        uv=np.linalg.solve([[b[0]-a[0],c[0]-a[0]],[b[2]-a[2],c[2]-a[2]]],[q.x-a[0],q.y-a[2]])
        return p.distance(q),float(a[1]+uv[0]*(b[1]-a[1])+uv[1]*(c[1]-a[1]))
    return height

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('osm',type=Path);p.add_argument('paved',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    if a.osm.stat().st_size>4*1024*1024 or digest(a.osm.read_bytes())!=OSM_SHA:raise ValueError('OSM snapshot identity')
    b=get_rows(a.osm,'osm_buildings',[32708443,79172234]);r=get_rows(a.osm,'osm_roads',[32708444,88851676,165222537]);height=paved_reader(a.paved)
    gate,marianna=b[32708443][0],b[79172234][0]
    if not gate.is_valid or not marianna.is_valid or gate.geom_type!='Polygon' or marianna.geom_type!='Polygon':raise ValueError('source footprints')
    rect=gate.minimum_rotated_rectangle
    corners=np.asarray(rect.exterior.coords[:4]);A=corners[np.argmin(corners[:,1])];d=corners-A
    # Choose the shorter, NW-directed edge as facade axis and perpendicular NE depth.
    candidates=[q for q in d if np.linalg.norm(q)>0 and q[0]<0 and q[1]>0]
    U=min(candidates,key=np.linalg.norm);W=float(np.linalg.norm(U));u=U/W;v=np.array([u[1],-u[0]])
    transform=[*u,*v,-u@A,-v@A];G=affine_transform(gate,transform);D=float(G.bounds[3])
    if not 19<W<22 or not 21<D<24:raise ValueError('unexpected gate dimensions')
    def en(x,d):return A+u*x+v*d
    def pos(x,y,d):
        e,n=en(x,d);return (e-ORIGIN[0],y-ORIGIN[2],ORIGIN[1]-n)
    scene=trimesh.Scene();parts=[]
    def add(name,vertices,faces,material,closed=True):
        m=trimesh.Trimesh(vertices=np.asarray(vertices),faces=np.asarray(faces),process=True)
        m.fix_normals()
        if len(m.faces)==0 or not np.isfinite(m.vertices).all() or np.any(m.area_faces<=1e-10):raise ValueError('degenerate '+name)
        if closed and (not m.is_watertight or not m.is_winding_consistent or m.volume<=0):raise ValueError('non-solid '+name)
        m.visual=trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(name=material,baseColorFactor=COLORS[material],metallicFactor=0,roughnessFactor=.9))
        scene.add_geometry(m,node_name=name,geom_name=name);parts.append({'name':name,'vertices':len(m.vertices),'triangles':len(m.faces),'closed':closed})
    def loft(name,P,front,back,material):
        # Shared indexed boundary and constrained cap triangles.
        keys={};verts=[];faces=[]
        def vertex(xy,side):
            k=(*xy,side)
            if k not in keys:keys[k]=len(verts);verts.append((front if side==0 else back)(*xy))
            return keys[k]
        for t in shapely.constrained_delaunay_triangles(P).geoms:
            xy=list(t.exterior.coords)[:3]
            for s in (0,1):faces.append([vertex(q,s) for q in xy])
        for ring in [P.exterior,*P.interiors]:
            for x,y in zip(ring.coords,list(ring.coords)[1:]):
                j,k,l,m=vertex(x,0),vertex(y,0),vertex(y,1),vertex(x,1);faces.extend([(j,k,l),(j,l,m)])
        add(name,verts,faces,material)
    paths=[];widths=[1.8,4.4,1.8];springs=[2.6,3.0,2.6];base=367.8
    for i,w,s in zip([88851676,32708444,165222537],widths,springs):
        line=r[i][0].intersection(gate);l=affine_transform(line,transform)
        if l.geom_type!='LineString' or l.length<20:raise ValueError('missing continuous passage')
        c=sorted(l.coords,key=lambda q:q[1]);x0,x1=c[0][0],c[-1][0]
        if c[0][1]>.15 or D-c[-1][1]>.15:raise ValueError('passage does not cross gate')
        sampled=[height(line.interpolate(t,normalized=True)) for t in np.linspace(0,1,25)]
        covered=[z for gap,z in sampled if gap<.001]
        paths.append({'osm_way':i,'centres':[x0,x1],'width_estimate_m':w,'spring_above_base_estimate_m':s,'source_paved_samples':len(covered),'source_paved_z_range': [min(covered),max(covered)] if covered else None,'mapped_maxheight':r[i][1].get('maxheight')})
    # The opening centreline follows each actual mapped passage from end to end.
    ref=[(d['centres'][0]+d['centres'][1])/2 for d in paths]
    def arch(c,w,s):
        return Polygon([(c-w/2,-1),(c+w/2,-1)]+[(c+w/2*math.cos(t),s+w/2*math.sin(t)) for t in np.linspace(0,math.pi,25)])
    section=box(0,0,W,8.0)
    for c,w,s in zip(ref,widths,springs):section=section.difference(arch(c,w,s))
    if section.geom_type!='Polygon' or not section.is_valid:raise ValueError('gate section')
    anchors=[0.]+[x for c,w in zip(ref,widths) for x in (c-w/2,c+w/2)]+[W]
    def at(side):
        target=[0.]+[x for rec,w in zip(paths,widths) for x in (rec['centres'][side]-w/2,rec['centres'][side]+w/2)]+[W]
        if np.any(np.diff(target)<=0):raise ValueError('passage intersects pier')
        return lambda x,y:pos(float(np.interp(x,anchors,target)),base+y,side*D)
    loft('Gate_three_passage_body',section,at(0),at(1),'stone')
    def block(name,x0,d0,x1,d1,y0,y1,mat):
        if x1<=x0 or d1<=d0 or y1<=y0:raise ValueError('invalid block')
        loft(name,box(x0,d0,x1,d1),lambda x,d:pos(x,y0,d),lambda x,d:pos(x,y1,d),mat)
    # Photo-informed upper gallery: open inner facade, closed outer masonry.
    block('Gate_upper_outer_wall',0,0,W,1.0,base+8,base+10.5,'stone')
    for j,x in enumerate((0.,W/3,2*W/3,W-1.0)):
        block('Gate_gallery_pier_'+str(j),x,D-1,min(W,x+1),D,base+8,base+10.5,'stone')
    block('Gate_gallery_parapet',0,D-.45,W,D,base+8,base+8.9,'stone')
    for j,x in enumerate((0.,W-.8)):block('Gate_upper_side_'+str(j),x,1,x+.8,D-1,base+8,base+10.5,'stone')
    # Rectangular hipped roof, with illustrative pitch and no copied texture.
    eaves=base+10.5;ridge=eaves+2.3;verts=[pos(0,eaves,0),pos(W,eaves,0),pos(W,eaves,D),pos(0,eaves,D),pos(W/2,ridge,W/2),pos(W/2,ridge,D-W/2)]
    add('Gate_hipped_roof',verts,[(0,1,4),(1,2,5),(1,5,4),(2,3,5),(3,0,4),(3,4,5),(0,3,2),(0,2,1)],'roof')
    # Marianna: exact mapped outline, provisional floor/eave heights. A roof
    # distance field on a noded lattice gives an illustrative pitched mass.
    M=affine_transform(marianna,transform);a0,b0=np.asarray(marianna.exterior.coords[:2]);t=(b0-a0)/np.linalg.norm(b0-a0);normal=np.array([-t[1],t[0]])
    if marianna.covers(Point((a0+b0)/2+normal)):normal=-normal
    controls=[height(Point(a0+(b0-a0)*t+normal)) for t in np.linspace(.1,.9,5)]
    if max(g for g,z in controls)>.25:raise ValueError('frontage lacks surveyed paved evidence')
    floor=float(np.median([z for g,z in controls]));bottom=floor-.8;top=floor+9.0
    loft('Marianna_mapped_footprint',M,lambda x,d:pos(x,bottom,d),lambda x,d:pos(x,top,d),'plaster')
    # Split the outline by a 2m grid; all roof triangles lie within the footprint.
    x0,d0,x1,d1=M.bounds;lines=[M.boundary]+[LineString([(x,d0-1),(x,d1+1)]) for x in np.arange(math.floor(x0),x1,2)]+[LineString([(x0-1,d),(x1+1,d)]) for d in np.arange(math.floor(d0),d1,2)]
    cells=[c for c in polygonize(shapely.union_all(lines)) if M.covers(c.representative_point())]
    roof_v=[];roof_f=[];roof_area=0.
    for c in cells:
        for tri in shapely.constrained_delaunay_triangles(c).geoms:
            xy=list(tri.exterior.coords)[:3];j=len(roof_v);roof_area+=tri.area
            roof_v.extend(pos(x,top+min(2.8,.45*M.boundary.distance(Point(x,d))),d) for x,d in xy);roof_f.append((j,j+1,j+2))
    if abs(roof_area-M.area)>.0001:raise ValueError('roof coverage')
    add('Marianna_illustrative_pitched_roof',roof_v,roof_f,'roof',closed=False)
    # Candidate frontage immediately adjacent to gate. Simple architectural
    # masses, not copied imagery or exact window measurements.
    f0,f1=list(M.exterior.coords[:2]);fx=np.array(f0);ft=np.array(f1)-fx;length=float(np.linalg.norm(ft));ft/=length;fn=np.array([-ft[1],ft[0]])
    if M.covers(Point(fx+ft*length/2+fn)):fn=-fn
    def facade(name,l0,l1,depth0,depth1,y0,y1,mat):
        def P(x,d,y):return pos(*(lambda w:(w[0],y,w[1]))(fx+ft*x+fn*d))
        loft(name,box(l0,depth0,l1,depth1),lambda x,d:P(x,d,y0),lambda x,d:P(x,d,y1),mat)
    for level in (1,2):
        y=floor+level*3
        facade('Marianna_balcony_'+str(level),.5,length-.5,0,1.05,y,y+.2,'stone')
        facade('Marianna_balcony_rail_'+str(level),.5,length-.5,1.0,1.06,y+.2,y+.97,'dark')
        for j,c in enumerate(np.linspace(2,length-2,3)):
            facade(f'Marianna_window_{level}_{j}',c-.55,c+.55,.015,.04,y+.2,y+2.45,'glass')
            for k,off in enumerate((-0.82,.82)):facade(f'Marianna_shutter_{level}_{j}_{k}',c+off-.24,c+off+.24,.02,.08,y+.2,y+2.45,'shutter')
    for j,c in enumerate(np.linspace(2,length-2,3)):
        facade('Marianna_shop_bay_'+str(j),c-1.05,c+1.05,.015,.05,floor+.15,floor+2.8,'dark')
        facade('Marianna_shop_glazing_'+str(j),c-.85,c+.85,.05,.08,floor+.3,floor+2.4,'glass')
    blob=trimesh.exchange.gltf.export_glb(scene,include_normals=True)
    loaded=trimesh.load(io.BytesIO(blob),file_type='glb',force='scene',process=False)
    if len(loaded.geometry)!=len(parts):raise ValueError('GLB part count')
    for row in parts:
        m=loaded.geometry[row['name']]
        if len(m.faces)!=row['triangles'] or not np.isfinite(m.vertices).all():raise ValueError('GLB changed geometry')
        if row['closed'] and not m.is_watertight:raise ValueError('GLB not closed')
    # Sample actual exported gate mesh intersections along the mapped road,
    # not just the input section. This is diagnostic vertical clearance, not
    # a swept vehicle envelope or native collision/real-world certification.
    triangles=np.concatenate([m.triangles for name,m in loaded.geometry.items() if name.startswith('Gate_')])
    gpoly=[];gtri=[]
    for tri in triangles:
        q=Polygon(tri[:,[0,2]])
        if q.area>1e-10:gpoly.append(q);gtri.append(tri)
    gt=STRtree(gpoly);clear=[]
    line=r[32708444][0].intersection(gate)
    for t0 in np.linspace(.02,.98,49):
        p0=line.interpolate(t0,normalized=True);gap,z0=height(p0)
        if gap>.001:raise ValueError('missing sampled main road height')
        p=Point(p0.x-ORIGIN[0],ORIGIN[1]-p0.y);ys=[]
        for j in gt.query(p,predicate='covered_by'):
            aa,bb,cc=gtri[int(j)]
            uv=np.linalg.solve([[bb[0]-aa[0],cc[0]-aa[0]],[bb[2]-aa[2],cc[2]-aa[2]]],[p.x-aa[0],p.y-aa[2]])
            y=ORIGIN[2]+aa[1]+uv[0]*(bb[1]-aa[1])+uv[1]*(cc[1]-aa[1])
            if y>=z0:ys.append((float(y-z0),float(np.cross(bb-aa,cc-aa)[1])))
        if not ys:raise ValueError('no gate soffit over mapped centreline')
        distance,normal_y=min(ys,key=lambda v:v[0])
        if distance<3.1 or normal_y>=0:raise ValueError('visual main passage fails sampled height/soffit requirement')
        clear.append(distance)
    if np.min(loaded.geometry['Marianna_illustrative_pitched_roof'].face_normals[:,1])<=0:raise ValueError('roof winding')
    a.output.mkdir(parents=True,exist_ok=False)
    (a.output/'landmarks-provisional.glb').write_bytes(blob)
    report={'scope':'c04_separate_landmark_massing','osm_reference_sha256':OSM_SHA,'paved_sha256':PAVED_SHA,'origin':ORIGIN,'attribution':ATTR,
            'gate_osm_way':32708443,'gate_rect_width_depth_m':[W,D],'gate_footprint_area_m2':gate.area,'gate_rect_difference_m2':gate.symmetric_difference(rect).area,'gate_base_estimate_m':base,'gate_eave_estimate_m':eaves,'gate_roof_ridge_estimate_m':ridge,'passages':paths,'sampled_visual_main_passage_clearance_m':{'count':len(clear),'minimum':min(clear),'maximum':max(clear),'not_native_clearance':True},
            'marianna_osm_way':79172234,'marianna_footprint_area_m2':marianna.area,'marianna_frontage_paved_controls':controls,'marianna_floor_estimate_m':floor,'marianna_eave_estimate_m':top,'marianna_roof_area_m2':roof_area,'parts':parts,'glb_sha256':digest(blob),'geometry_verified_only':True,'exact_dimensions_verified':False,'native_clearance_verified':False,'collision_enabled':False,'production_admitted':False}
    (a.output/'receipt.json').write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+'\n')
    (a.output/'README.txt').write_text('Provisional visual massing, separate from the DBGT/AGEA reference scene. Import alongside the original C04 GLB with no translation. '+ATTR+'\nGate dimensions/arches, roof pitch and facade details are illustrative. No source photographs embedded. No gameplay or collision admission.\n')
    print(json.dumps({k:v for k,v in report.items() if k!='parts'},indent=2))
if __name__=='__main__':main()
