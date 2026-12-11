"""Scaled-orthographic calibration of an OEM CAD diagram against known hardpoints, and 3D reconstruction of
picked diagram features: centreline points (ray ∩ x=0 plane) and symmetric L/R pairs (least squares).
usage: diagram-camera.py PICKS.json OUT.json
PICKS: {"known": {name: {"px": [u, v], "xyz": [x,y,z]}}, "on_axis": {name: {"px": [u,v], "p0": [..], "dir": [..]}},
        "centre": {name: [u, v]}, "pairs": {name: {"L": [u,v], "R": [u,v]}}}   (pixels in original image)"""
import sys, json, numpy as np
from scipy.optimize import least_squares
S = json.load(open(sys.argv[1]))
def basis(a, e):
    D = np.array([np.cos(e) * np.sin(a), -np.cos(e) * np.cos(a), -np.sin(e)])   # camera viewing direction
    r = np.cross(D, [0, 0, 1.]); r /= np.linalg.norm(r); u = np.cross(r, D); return D, r, u
def proj(p, x):
    a, e, k, u0, v0 = x[:5]; D, r, u = basis(a, e); p = np.atleast_2d(p)
    return np.c_[k * p @ r + u0, -k * p @ u + v0]
K = S['known']; A = S.get('on_axis', {})
def resid(x):
    out = []
    for n, d in K.items(): out += list(proj(d['xyz'], x)[0] - d['px'])
    for j, (n, d) in enumerate(A.items()):
        p = np.array(d['p0']) + x[5 + j] * np.array(d['dir']); out += list(proj(p, x)[0] - d['px'])
    return np.array(out)
best = None
for a0 in np.radians(np.arange(-180, 180, 20)):
    for e0 in np.radians([10, 25, 40]):
        x0 = np.r_[a0, e0, 500, 360, 360, [0.1] * len(A)]
        r = least_squares(resid, x0)
        if best is None or r.cost < best.cost: best = r
x = best.x; res = resid(x).reshape(-1, 2)
D, rr, uu = basis(x[0], x[1])
print('azimuth %.1f elev %.1f scale %.1f px/m' % (np.degrees(x[0]), np.degrees(x[1]), x[2]), 'rms px %.2f' % np.sqrt((res ** 2).mean()))
print('residuals', dict(zip(list(K) + list(A), [list(np.round(r, 1)) for r in res])))
out = dict(camera=dict(azimuth_deg=float(np.degrees(x[0])), elevation_deg=float(np.degrees(x[1])), px_per_m=float(x[2]), u0=float(x[3]), v0=float(x[4]),
                       rms_px=float(np.sqrt((res ** 2).mean())), mm_per_px=float(1000 / x[2])),
           on_axis={n: float(x[5 + j]) for j, n in enumerate(A)}, points={})
def inv_centre(px):                 # ray through pixel, intersect x = 0
    u, v = px; base = rr * (u - x[3]) / x[2] + uu * -(v - x[4]) / x[2]   # point on image plane through origin
    t = -base[0] / D[0]; return base + t * D
for n, px in S.get('centre', {}).items(): out['points'][n] = dict(xyz=list(np.round(inv_centre(px), 4)), kind='centreline')
for n, d in S.get('pairs', {}).items():
    def rp(p): return np.r_[proj(p, x)[0] - d['L'], proj(p * [-1, 1, 1], x)[0] - d['R']]
    sol = least_squares(rp, [0.1, -0.5, 0.5]); p = sol.x
    out['points'][n] = dict(xyz=list(np.round(p, 4)), kind='pair (+X=L)', resid_px=float(np.sqrt((sol.fun ** 2).mean())))
def backproj(px):
    u, v = px; return rr * (u - x[3]) / x[2] + uu * -(v - x[4]) / x[2]
for n, d in S.get('lines', {}).items():          # straight bilateral member: L image line and R image line
    qL = [backproj(p) for p in d['L']]; qR = [backproj(p) * [-1, 1, 1] for p in d['R']]
    nL = np.cross(qL[1] - qL[0], D); nR = np.cross(qR[1] - qR[0], D * [-1, 1, 1])
    dirn = np.cross(nL, nR); dirn /= np.linalg.norm(dirn)
    # a point on both planes: least squares with the two plane equations + closest to the L endpoints' rays
    A_ = np.array([nL, nR]); b_ = np.array([nL @ qL[0], nR @ qR[0]])
    p0 = np.linalg.lstsq(A_, b_, rcond=None)[0]
    ends = []
    for q in qL:                                   # end points: closest points between L rays and the 3D line
        M = np.array([dirn, -D]).T; t = np.linalg.lstsq(M, q - p0, rcond=None)[0]; ends.append(p0 + t[0] * dirn)
    out['points'][n] = dict(xyz=[list(np.round(e, 4)) for e in ends], kind='line (+X=L) end points')
for n, d in out['points'].items(): print(f"{n:28s} {d['xyz']}  {d['kind']}  {d.get('resid_px', '')}")
json.dump(out, open(sys.argv[2], 'w'), indent=1)
