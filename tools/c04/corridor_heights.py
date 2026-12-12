# SPDX-License-Identifier: GPL-3.0-only
"""Generalize the C04 pavement lattice and screened curb/terrain collar."""
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
import shapely
from shapely.strtree import STRtree

from tools.c04.road_grade_reconstruction import STEP, basis
from tools.c04.corridor_sources import as_local, rows


def survey_axes(ds, bounds, corridor, roads, sample):
    xyz, source_ids = [], []
    shapely.prepare(corridor)
    shapely.prepare(roads)
    for fid, original, _ in rows(ds, "EL_STR", bounds):
        for line in shapely.get_parts(original):
            v = shapely.get_coordinates(line, include_z=True)
            s = np.r_[0., np.cumsum(np.linalg.norm(np.diff(v[:, :2], axis=0), axis=1))]
            if s[-1] < 2:
                continue
            d = np.linspace(0, s[-1], int(np.ceil(s[-1] / 1.5)) + 1)
            xy = as_local(np.array([np.interp(d, s, v[:, axis]) for axis in (0, 1)]).T)
            p = shapely.points(xy)
            good = shapely.covers(corridor, p) & shapely.covers(roads, p)
            z = np.interp(d, s, v[:, 2])
            good &= np.isfinite(z) & (z > 200) & (z < 550)
            if np.any(good):
                xyz.extend(np.column_stack([xy[good], z[good] - 360]))
                source_ids.extend([fid] * int(good.sum()))
    xyz = np.asarray(xyz)
    measured = sample(xyz[:, :2])
    difference = xyz[:, 2] - measured
    # Require nearby survey observations on the same road. Isolated XYZ
    # disagreements remain diagnostics and do not control the fitted surface.
    discrepant = np.zeros(len(xyz), dtype=bool)
    ids = np.asarray(source_ids)
    for fid in np.unique(ids):
        idx = np.flatnonzero(ids == fid)
        for i in idx[np.abs(difference[idx]) > .65]:
            near = idx[np.linalg.norm(xyz[idx, :2] - xyz[i, :2], axis=1) < 4]
            agrees = np.abs(difference[near] - difference[i]) < .7
            discrepant[i] = np.count_nonzero(agrees & (np.abs(difference[near]) > .5)) >= 3
    return xyz, ids, difference, discrepant


def distance_to(points, g):
    """Measure distance to long road networks via indexed boundary segments."""
    shapely.prepare(g)
    dist = np.zeros(len(points))
    outside = ~shapely.covers(g, points)
    if not np.any(outside):
        return dist
    lines = []
    pending = [g]
    while pending:
        part = pending.pop()
        if part.geom_type in ("LineString", "LinearRing"):
            xy = shapely.get_coordinates(part)
            lines.extend(np.stack([xy[:-1], xy[1:]], axis=1))
        elif part.geom_type == "Polygon":
            pending.extend(shapely.get_rings(part))
        else:
            pending.extend(part.geoms)
    tree = STRtree(shapely.linestrings(lines))
    dist[outside] = shapely.distance(points[outside], tree.geometries[tree.nearest(points[outside])])
    return dist


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def grid(bounds, step, padding):
    lo = np.floor(np.array(bounds[:2]) / step) * step - padding
    hi = np.ceil(np.array(bounds[2:]) / step) * step + padding
    x, y = [np.arange(a, b + step * .5, step) for a, b in zip(lo, hi)]
    return np.column_stack([q.ravel() for q in np.meshgrid(x, y)]), (len(y), len(x)), lo


def fit(roads, domain, sample, axes):
    # Apply the same 2 m bilinear basis and second-difference regularization
    # as Colle Aperto. Solve only the band influencing the drive surface.
    nodes, shape, lo = grid(domain.bounds, STEP, 4)
    h, w = shape
    node_points = shapely.points(nodes)
    band = roads.buffer(11)
    shapely.prepare(band)
    active_mask = shapely.covers(band, node_points)
    active = np.flatnonzero(active_mask)
    index = np.arange(len(nodes)).reshape(shape)
    triplets = np.vstack([
        np.column_stack([q.ravel() for q in (index[:, :-2], index[:, 1:-1], index[:, 2:])]),
        np.column_stack([q.ravel() for q in (index[:-2], index[1:-1], index[2:])]),
    ])
    triplets = triplets[np.any(active_mask[triplets], axis=1)]
    L = sparse.csr_matrix((np.tile([1., -2., 1.], len(triplets)),
                           (np.repeat(np.arange(len(triplets)), 3), triplets.ravel())),
                          shape=(len(triplets), h*w))
    obs, _, _ = grid(domain.bounds, 1, 0)
    interior_road = roads.buffer(-.80)
    shapely.prepare(interior_road)
    interior = shapely.covers(interior_road, shapely.points(obs))
    obs = obs[interior]
    zz = sample(obs)
    # A true steep plane can be observed consistently. Reject local raster
    # steps via second differences instead of rejecting steep planes by grade.
    east, south = np.array([1., 0.]), np.array([0., 1.])
    curvature = np.maximum(abs(sample(obs + east) + sample(obs - east) - 2*zz),
                           abs(sample(obs + south) + sample(obs - south) - 2*zz))
    xyz, fids, delta, suspect = axes
    if np.any(suspect):
        distance, idx = cKDTree(xyz[suspect, :2]).query(obs)
        residual = np.abs(zz - xyz[suspect, 2][idx])
        reduced = (distance < 3.5) & (residual > .65)
    else:
        reduced = np.zeros(len(obs), bool)
    good = np.isfinite(zz) & np.isfinite(curvature) & (curvature < .45)
    raster_weights = np.where(reduced[good], .045, 1.)
    control = xyz[suspect]
    points = np.vstack([obs[good], control[:, :2]])
    dz = np.r_[zz[good], control[:, 2]]
    weights = np.r_[raster_weights, np.repeat(4., len(control))]
    A = basis(points, shape=shape, offset=lo)
    prior = sample(nodes)
    prior = np.nan_to_num(prior)
    free = L[:, active].tocsr()
    fixed_prior = prior.copy()
    fixed_prior[active] = 0
    M = A[:, active].tocsr()
    dist = distance_to(node_points[active], roads)
    w0 = np.where(dist > 8, .10, .0001)
    weighted = M.multiply(weights[:, None]).tocsr()
    lhs = (M.T @ weighted + 5. * (free.T @ free) + sparse.diags(w0)).tocsc()
    rhs = M.T @ (weights * (dz - A @ fixed_prior)) - 5. * free.T @ (L @ fixed_prior) + w0 * prior[active]
    prior[active] = spsolve(lhs, rhs)
    if not np.isfinite(prior).all():
        raise ValueError("nonfinite road lattice")

    def field(xy):
        return basis(xy, shape=shape, offset=lo) @ prior

    result = {
        "dtm_controls": int(good.sum()), "suppressed_incompatible_dtm_controls": int(np.count_nonzero(reduced & good)),
        "original_axis_controls_on_evidenced_dtm_disagreement": int(suspect.sum()),
        "axis_control_source_fids": np.unique(fids[suspect]).tolist(),
        "max_axis_to_dtm_disagreement_m": float(np.max(abs(delta[suspect]), initial=0)),
        "control_residual_rms_m": float(np.sqrt(np.average((field(points) - dz)**2, weights=weights))),
        "free_lattice_nodes": len(active),
    }
    return field, result


def height_field(xy, face_ids, road, barrier, sample, field):
    points = shapely.points(xy)
    distance = distance_to(points, road)
    height = sample(xy)
    if not np.isfinite(height).all():
        raise ValueError("DTM has voids inside the collider footprint")
    near = distance < 10
    setback = distance_to(points[near], barrier)
    weight = smooth((10 - distance[near]) / 9) * np.maximum(smooth(setback / 3), smooth(1 - distance[near]))
    height[near] += (field(xy[near]) - height[near]) * weight
    height[face_ids] = field(xy[face_ids])
    return height
