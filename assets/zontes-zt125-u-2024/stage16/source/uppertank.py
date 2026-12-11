"""Stage 16 upper tank: dark tank top, keyhole top cover and six-notch filler lid.

Evidence (see fit/shoulder-profile.json, reference-register.json, compatibility-register.json):
* The dark-top / matte-blue boundary is measured in calibrated lateral fitting views (tank-shoulder.py). Its height and
  fore-aft position come from the photos; its lateral position from the Stage 15 cover surface at that height.
* The top cover 1020412-317052 is shared by the U and U1 (OEM catalogue). Its keyhole planform is traced from the
  near-overhead isolated photo of the MY2024 donor cover (clicmotor MT-ZT125-0132, IMG_8275), normalised by the lid
  diameter; the lid diameter (0.100 m) and lid centre (y -0.767) are retained from Stage 15 (estimated, +/-10 mm).
* The lid has six notches (isolated donor photo and U1 overhead photo); Stage 15 had five.
* The crown height along the centre line is kept from Stage 15, so the side silhouettes fitted on horizontal views
  are not changed. Transverse shape of the dark top: even polynomial through the Stage 15 cover surface samples.
"""
import bmesh
from mathutils.bvhtree import BVHTree
def cited16(name):return json.loads((D/'fit'/name).read_text())
prof=cited16('shoulder-profile.json')['stations']
PY=[-.935,-.90,-.87]+[s['y'] for s in prof];PX=[.100,.103,.105]+[s['x'] for s in prof];PZ=[.926,.928,.928]+[s['z'] for s in prof]
xb=lambda y:float(np.interp(y,PY,PX));zb=lambda y:float(np.interp(y,PY,PZ))
dg=bpy.context.evaluated_depsgraph_get()
def bvh(names):
    vs=[];fs=[];off=0
    for n in names:
        o=obj(n).evaluated_get(dg);me=o.to_mesh();M=o.matrix_world
        vs+=[M@v.co for v in me.vertices];fs+=[tuple(off+k for k in p.vertices) for p in me.polygons];off+=len(me.vertices);o.to_mesh_clear()
    return BVHTree.FromPolygons(vs,fs)
covers=bvh(['Painted knee and tank cover left','Painted knee and tank cover right'])
surround=bvh(['Dorsal keyless filler surround'])
def top_z(tree,x,y):
    h=tree.ray_cast(V((x,y,1.4)),V((0,0,-1)),1.0);return None if h[0] is None else h[0].z
surface_mat=obj('Dorsal keyless filler surround').data.materials[0]
lid_mat=obj('Five scallop filler lid').data.materials[0]
def build(name,parent,verts,faces,mat,thick=0,subdiv=1,smooth=True):
    org=sum(verts,V())/len(verts);me=bpy.data.meshes.new(name);me.from_pydata([v-org for v in verts],[],faces)
    bm=bmesh.new();bm.from_mesh(me);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.normal_update()
    if sum(f.normal.z*f.calc_area() for f in bm.faces)<0:bmesh.ops.reverse_faces(bm,faces=list(bm.faces))  # outward = up, so the wall grows downward
    bm.to_mesh(me);bm.free()
    me.materials.append(mat)
    for f in me.polygons:f.use_smooth=smooth
    ob=attach(bpy.data.objects.new(name,me),parent,Matrix.Translation(org))
    if subdiv:m=ob.modifiers.new('Surface smoothing','SUBSURF');m.levels=m.render_levels=subdiv
    if thick:s=ob.modifiers.new('Moulding wall','SOLIDIFY');s.thickness=thick;s.offset=-1;s.use_even_offset=True
    return ob
# ---- Stage 15 tank-top envelope (seamed dorsal pressing pair, keyless surround, lid, painted covers), sampled before removal.
LID_Y=-.767
PRESS=['Tank dorsal pressing left','Tank dorsal pressing right']
s15top=bvh(PRESS+['Dorsal keyless filler surround','Five scallop filler lid','Painted knee and tank cover left','Painted knee and tank cover right'])
press=bvh(PRESS)
# side-silhouette ceiling: highest Stage 15 tank-top point at each station; no new part rises above it
CEY=np.linspace(-1.0,-.55,91);CEZ=[max([z for z in (top_z(s15top,x,y) for x in np.linspace(-.12,.12,49)) if z is not None] or [0.]) for y in CEY]
ceil=lambda y:float(np.interp(y,CEY,CEZ))
def press_half_width(y):
    hit=[x for x in np.linspace(0,.12,121) if top_z(press,x,y) is not None or top_z(press,-x,y) is not None]
    return max(hit) if hit else None
# ---- dark top moulding (one continuous part replacing the seamed pair). Half width: measured shoulder boundary where
# measured (y -.85..-.61), else the Stage 15 pressing width. Section: smoothed Stage 15 upper envelope, clamped to the
# ceiling (4 mm lower under the keyhole cover, which then restores the ceiling).
YS=np.linspace(-.992,-.560,55);log=[];rows=[]
for y in YS:
    pw=press_half_width(y);meas=-.85<=y<=-.61
    w=xb(y) if meas else (pw or xb(y))
    if not meas and pw and -.935<y<-.85:w=float(np.interp(y,[-.935,-.85],[pw,xb(-.85)]))
    xs_=np.linspace(0,w,40);zs=[top_z(s15top,x,y) for x in xs_];ok=[(x,z) for x,z in zip(xs_,zs) if z is not None]
    a=np.array(ok);under_cover=(LID_Y-.055)<=y<=-.607
    c0=ceil(y)-(.004 if under_cover else 0.)
    zz=a[:,1]+.0015;sm_=np.convolve(np.pad(zz,3,mode='edge'),np.ones(7)/7,'valid');env=np.minimum(np.maximum(sm_,zz),c0)
    rows.append((y,w,(c0,a[:,0],env)));log.append(dict(y=round(float(y),3),half_width=round(float(w),4),half_width_source='measured shoulder' if meas else 'Stage 15 pressing / interpolated',
        centre_z=round(float(env[0]),4),ceiling=round(ceil(y),4)))
T=np.linspace(-1,1,41);verts=[];faces=[]
for y,w,(c0,xs_,env) in rows:
    for t in T:
        x=t*(w+.002);zf=float(np.interp(abs(x),xs_,env))
        if abs(t)>.97:zf-=.0035  # rolled edge onto the blue cover
        verts.append(V((x,y,zf)))
n=len(T)
for j in range(len(rows)-1):
    for k in range(n-1):faces.append((j*n+k,j*n+k+1,(j+1)*n+k+1,(j+1)*n+k))
press_mat=obj(PRESS[0]).data.materials[0]
drop(tuple(PRESS))
dark=build('Tank dorsal pressing dark top',body,verts,faces,press_mat,thick=.0025,subdiv=0)
# ---- keyhole top cover (shared part 1020412-317052): planform traced from IMG_8275 in lid diameters
LID_Y=-.767;LID_R=.050;RH=.055
def half_width(y):
    d=y-LID_Y
    if d<-RH:return 0.
    if d<=.020:return float(np.sqrt(max(RH*RH-d*d,0)))      # lid housing (circle), widest just behind the lid centre
    if d<=.050:return float(np.interp(d,[.020,.050],[np.sqrt(RH*RH-.02**2),.0425]))
    if d<=.129:return .0425
    return float(np.interp(d,[.129,.175,.193],[.0425,.020,.006]))
# the tail beyond y -.607 (to LID_Y+.193) tucks under the rider seat: not modelled, not visible
CY=np.linspace(LID_Y-RH+.0005,-.607,46);CT=np.linspace(-1,1,25);cv=[];cf=[]
bpy.context.view_layer.update();darktree=bvh(['Tank dorsal pressing dark top'])
for y in CY:
    w=half_width(y);zc=ceil(y)
    for t in CT:
        x=t*w;base=top_z(darktree,x,y) or ceil(y)-.004
        rise=max(zc-base,.004)  # centre line restores the Stage 15 ceiling
        zz=min(base+rise*(1-abs(t)**4),ceil(y)-.0005)
        if abs(t)>.95:zz=base+.0008
        cv.append(V((x,y,zz)))
n=len(CT)
for j in range(len(CY)-1):
    for k in range(n-1):cf.append((j*n+k,j*n+k+1,(j+1)*n+k+1,(j+1)*n+k))
drop(('Dorsal keyless filler surround','Five scallop filler lid'))
cover=build('Dorsal keyless filler surround keyhole cover',body,cv,cf,surface_mat,thick=.003)
# ---- six-notch lid on its housing ring
bpy.context.view_layer.update();ctree=bvh(['Dorsal keyless filler surround keyhole cover'])
lz=.985-.0045;  # lid top kept at the Stage 15 lid height (z .985)
lv=[V((0,LID_Y,lz+.004))];lf=[];NR,NA=12,96
for r_i in range(1,NR+1):
    r=LID_R*r_i/NR
    for a_i in range(NA):
        a=tau*a_i/NA
        # notch: radial scoop at 60 degree spacing, one pointing forward (-Y); deeper toward the rim
        da=min(abs(((a-pi/2)+pi/6)%(pi/3)-pi/6),1)
        notch=max(0,1-da/.36)**1.5*min(1,max(0,(r/LID_R-.45)/.35))
        z=lz+.0045-.0015*(r/LID_R)**2-.0045*notch  # low dome proud of the housing ring; six finger notches
        lv.append(V((r*cos(a),LID_Y+r*sin(a),z)))
for a_i in range(NA):lf.append((0,1+a_i,1+(a_i+1)%NA))
for r_i in range(NR-1):
    for a_i in range(NA):
        p=1+r_i*NA;q=p+NA;lf.append((p+a_i,p+(a_i+1)%NA,q+(a_i+1)%NA,q+a_i))
lid=build('Six notch filler lid',body,lv,lf,lid_mat,thick=.003,subdiv=1)
# housing ring: raised collar between lid rim and the cover surface
hv=[];hf=[]
for a_i in range(NA):
    a=tau*a_i/NA;c,s_=cos(a),sin(a)
    for r,dz in ((LID_R+.0008,.0026),(LID_R+.0030,.0030),(RH,-.001)):
        x,y=r*c,LID_Y+r*s_;base=top_z(ctree,x,y) or lz
        hv.append(V((x,y,min((lz if r<RH else base)+dz,ceil(y)-.0005))))
for a_i in range(NA):
    for k in range(2):
        p=a_i*3+k;q=((a_i+1)%NA)*3+k;hf.append((p,q,q+1,p+1))
ring=build('Dorsal keyless filler surround lid housing',body,hv,hf,surface_mat,thick=.002,subdiv=1)
(D/'fit/uppertank-build.json').write_text(json.dumps(dict(dark_top=log,lid=dict(centre_y=LID_Y,radius=LID_R,housing_radius=RH,top_z=round(lz,4)),
   keyhole=dict(stations=[dict(y=round(float(y),4),half_width=round(half_width(y),4)) for y in CY])),indent=1))
