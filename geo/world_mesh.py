# SPDX-License-Identifier: GPL-3.0-only
"""BRMESH01 canonical diagnostic mesh serialization, with bounded decoding.

Coordinates are local X east, Y up, Z south in the declared source units.
This version does not allow production admission. No collision or rendering
backend may treat the unknown material identifier as calibrated friction.
"""
from dataclasses import dataclass
import hashlib
import math
import struct
import json
import os
from pathlib import Path
import tempfile

MAGIC=b"BRMESH01"
VERSION=1
EXTENDED_VERSION=2
SYNTHETIC_MATERIALS=(0,1,2)
DIAGNOSTIC=0
MAX_VERTICES=65536
MAX_TRIANGLES=131072
HEADER=struct.Struct("<8sIIII9d")
VERTEX=struct.Struct("<3fI")
TRIANGLE=struct.Struct("<5I")
MAX_PAYLOAD=HEADER.size+MAX_VERTICES*VERTEX.size+MAX_TRIANGLES*TRIANGLE.size
UNKNOWN_MATERIAL=0

@dataclass(frozen=True)
class Mesh:
    # origin order: east, north, height; vertices order: local x, y, z, source key.
    origin: tuple
    vertices: tuple
    triangles: tuple
    version: int=VERSION

def finite(values):
    return all(math.isfinite(x) for x in values)

def u32(x):
    return type(x) is int and 0<=x<=0xffffffff

def bounds(vertices):
    if not vertices:return (0.,)*6
    return tuple(min(v[i] for v in vertices) for i in range(3))+tuple(max(v[i] for v in vertices) for i in range(3))

def validate(mesh):
    if type(mesh.version) is not int or mesh.version not in (VERSION,EXTENDED_VERSION):
        raise ValueError("unsupported diagnostic version")
    if len(mesh.origin)!=3 or not finite(mesh.origin):
        raise ValueError("invalid source origin")
    nv,nt=len(mesh.vertices),len(mesh.triangles)
    if nv>MAX_VERTICES or nt>MAX_TRIANGLES or bool(nv)!=bool(nt):
        raise ValueError("mesh count budget or empty topology mismatch")
    for v in mesh.vertices:
        if len(v)!=4 or not finite(v[:3]) or not u32(v[3]):
            raise ValueError("invalid vertex")
    used=set()
    for t in mesh.triangles:
        if len(t)!=5 or not all(u32(x) for x in t):
            raise ValueError("invalid triangle record")
        a,b,c,material,source=t
        if max(a,b,c)>=nv or len({a,b,c})!=3 or material not in ((UNKNOWN_MATERIAL,) if mesh.version==VERSION else SYNTHETIC_MATERIALS):
            raise ValueError("invalid index or unsupported diagnostic material")
        p,q,r=(mesh.vertices[i] for i in (a,b,c))
        u=[q[i]-p[i] for i in range(3)];v=[r[i]-p[i] for i in range(3)]
        cross=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
        if not finite(cross) or (cross[1]<=0 if mesh.version==VERSION else not any(cross)):
            raise ValueError("degenerate or invalid winding for version")
        used.update((a,b,c))
    if len(used)!=nv:raise ValueError("unreferenced vertex")

def encode(mesh):
    # Validate the actual quantized representation, not only input doubles.
    if len(mesh.vertices)>MAX_VERTICES or len(mesh.triangles)>MAX_TRIANGLES:
        raise ValueError("mesh count budget exceeded")
    validate(mesh)
    vertices=tuple(VERTEX.unpack(VERTEX.pack(*v)) for v in mesh.vertices)
    q=Mesh(tuple(mesh.origin),vertices,tuple(mesh.triangles),mesh.version)
    validate(q)
    if any(max(abs(a[i]-b[i]) for i in range(3))>0.001 for a,b in zip(mesh.vertices,q.vertices)):
        raise ValueError("local float quantization exceeds one source-unit millesimal")
    return b"".join([HEADER.pack(MAGIC,q.version,DIAGNOSTIC,len(q.vertices),len(q.triangles),*q.origin,*bounds(q.vertices)),
        *(VERTEX.pack(*v) for v in q.vertices),*(TRIANGLE.pack(*t) for t in q.triangles)])

def decode(data):
    if not HEADER.size<=len(data)<=MAX_PAYLOAD:
        raise ValueError("invalid mesh byte length")
    magic,version,admission,nv,nt,*values=HEADER.unpack_from(data)
    if magic!=MAGIC or version not in (VERSION,EXTENDED_VERSION) or admission!=DIAGNOSTIC:
        raise ValueError("unsupported mesh version or admission")
    if nv>MAX_VERTICES or nt>MAX_TRIANGLES or len(data)!=HEADER.size+nv*VERTEX.size+nt*TRIANGLE.size:
        raise ValueError("mesh count/length mismatch")
    offset=HEADER.size+nv*VERTEX.size
    mesh=Mesh(tuple(values[:3]),tuple(VERTEX.iter_unpack(data[HEADER.size:offset])),
              tuple(TRIANGLE.iter_unpack(data[offset:])),version)
    validate(mesh)
    if tuple(values[3:])!=bounds(mesh.vertices):
        raise ValueError("mesh bounds mismatch")
    return mesh

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def publish(output,payload,report):
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    # Exclusively reserve destination; manifest published last as completion marker.
    output.mkdir()
    try:
        for name,data in (("mesh.brmesh",payload),("manifest.json",(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n").encode())):
            with tempfile.NamedTemporaryFile(dir=output,delete=False) as f:
                tmp=Path(f.name)
                try:
                    f.write(data);f.flush();os.fsync(f.fileno())
                    os.link(tmp,output/name)
                finally:tmp.unlink(missing_ok=True)
    except BaseException:
        for name in ("mesh.brmesh","manifest.json"):(output/name).unlink(missing_ok=True)
        output.rmdir()
        raise

