# SPDX-License-Identifier: GPL-3.0-only
"""Generalize the C04 pavement lattice and screened curb/terrain collar."""
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d
import shapely
from shapely.strtree import STRtree

from tools.c04.road_grade_reconstruction import STEP, basis
from tools.c04.corridor_sources import ORIGIN, as_local, rows

STATION_FRONTAGE = [(551772.17, 5061036.20), (551783.13, 5061033.71)]
# Along this open street the unrelated upper surfaces contradict both the
# municipal bare-earth road strip and transport spot levels. Keep their XY.
VIALE_DTM_CONTROLS = (3113, 1913, 1765, 3482, 3836)


def station_frame():
    a, b = as_local(STATION_FRONTAGE)
    tangent = (b - a) / np.linalg.norm(b - a)
    return a + .55 * (b - a), tangent, np.array([-tangent[1], tangent[0]])


def station_forecourt():
    middle, tangent, outward = station_frame()
    # From the surveyed frontage to the stone apron visible in the 2024
    # orthophoto. The outer collar blends into the existing mapped pavement.
    extents = np.array([[-5.65, -.2], [4.85, -.2], [5.4, 5.2],
                        [6.9, 8.8], [-9.2, 10.1], [-7.3, 5.1]])
    return shapely.Polygon(middle + extents[:, :1] * tangent + extents[:, 1:] * outward)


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
        if fid in VIALE_DTM_CONTROLS:
            continue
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


def viale_carriageway(line, xy, heights, sample):
    """Keep the measured road plane between the separate uphill terraces."""
    stations = np.linspace(0, line.length, 1 + int(np.ceil(line.length)))

    def frame(s):
        middle = shapely.get_coordinates(shapely.line_interpolate_point(line, s))
        head = shapely.get_coordinates(shapely.line_interpolate_point(line, np.minimum(s + 2, line.length)))
        tail = shapely.get_coordinates(shapely.line_interpolate_point(line, np.maximum(s - 2, 0)))
        direction = head - tail
        normal = direction[:, ::-1] * [-1, 1] / np.linalg.norm(direction, axis=1)[:, None]
        return middle, normal

    center, cross = frame(stations)
    slopes = np.column_stack([sample(center - cross), sample(center), sample(center + cross)])
    levels = gaussian_filter1d(np.median(slopes, axis=1), 1.6, mode="nearest")
    camber = gaussian_filter1d(np.clip((slopes[:, 2] - slopes[:, 0]) / 2, -.06, .06), 2.2, mode="nearest")
    points = shapely.points(xy)
    near = shapely.dwithin(points, line, 7.)
    chainage = shapely.line_locate_point(line, points[near])
    center, cross = frame(chainage)
    offset = np.sum((xy[near] - center) * cross, axis=1)
    # Keep both the longitudinal grade and the fitting transition along the
    # mapped street. Higher parallel drives remain beyond the road collar.
    weight = smooth((6.4 - abs(offset)) / 2.45)
    weight *= smooth(chainage / 9) * smooth((line.length - chainage) / 8)
    profile = np.interp(chainage, stations, levels) + offset * np.interp(chainage, stations, camber)
    correction = (profile - heights[near]) * weight
    heights[near] += correction
    return {"municipal_profile_samples": len(stations), "max_change_m": float(max(abs(correction)))}


def station_apron(ds, xy, height, sample, roads, road_vertices):
    """Reconcile the lower frontage with DTM and same-level transport spots."""
    center = as_local([551777., 5061023.])
    reach = 25.
    bounds = (551752., 5060998., 551802., 5061048.)
    source = []
    for layer, source_id in (("AC_VEI", 1269), ("AC_PED", 2286)):
        geom = next(g for fid, g, _ in rows(ds, layer, bounds) if fid == source_id)
        source.append(shapely.force_2d(geom))
    nearby_road, apron = shapely.transform(shapely.make_valid(source), as_local)
    region = shapely.union(nearby_road, apron)
    window = shapely.Point(center).buffer(reach)
    interior = region.buffer(-.85).intersection(window)
    points, _, _ = grid(interior.bounds, 1, 0)
    points = points[shapely.covers(interior, shapely.points(points))]
    observations = sample(points)
    supported = (observations + ORIGIN[2] >= 271.7) & (observations + ORIGIN[2] <= 273.25)
    points, observations = points[supported], observations[supported]
    if len(points) < 30:
        raise ValueError("insufficient lower station pavement controls")

    def basis_plane(coords):
        return np.column_stack([coords - center, np.ones(len(coords))])

    coefficients, _, rank, _ = np.linalg.lstsq(basis_plane(points), observations, rcond=None)
    if rank != 3:
        raise ValueError("station plane controls are collinear")
    forecourt = station_forecourt()
    candidates = shapely.points(xy)
    near = shapely.covers(forecourt.buffer(8.), candidates)
    middle, _, outward = station_frame()
    depth = (xy - middle) @ outward
    near &= (depth >= -.22) & (depth < 18.)
    on_road = np.zeros(len(xy), bool)
    on_road[road_vertices] = True
    # The canonical arrangement rounds vertices to a 1/64 m lattice. A
    # small collar absorbs differences between its edges and the survey ring.
    low_drive = nearby_road.buffer(.08)
    near &= ~on_road | shapely.covers(low_drive, candidates)
    points_near = xy[near]
    distance = shapely.distance(candidates[near], forecourt)
    road_distance = shapely.distance(candidates[near], roads.intersection(window).difference(low_drive))
    plane = basis_plane(points_near) @ coefficients
    separated = abs(sample(points_near) - plane)
    clear_collar = smooth((.9-separated) / .55) * smooth(1 - distance / 8.)
    weight = np.maximum(smooth(1 - distance / 2.4), clear_collar)
    weight *= smooth(road_distance / .85)
    before = height[near].copy()
    height[near] += (plane - height[near]) * weight
    return {
        "paved_source_fids": {"AC_VEI": 1269, "AC_PED": 2286},
        "fit_control_count": len(observations),
        "fit_rms_m": float(np.sqrt(np.mean((basis_plane(points) @ coefficients - observations)**2))),
        "max_height_change_m": float(np.max(np.abs(height[near] - before))),
        "reference_transport_spot_fid": 11969,
        "estimated_sill_asl_m": float((basis_plane(middle[None, :]) @ coefficients)[0] + ORIGIN[2]),
    }
