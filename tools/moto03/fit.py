# SPDX-License-Identifier: GPL-3.0-only
"""Fit three envelope parameters on an OCCT tessellation, independently of shading."""

import json
import os
from pathlib import Path

import cv2 as cv
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from vision import photo, pinhole, project


def silhouette(points, faces, camera, size):
    # Union of projected triangles, including cap boundaries and through-holes.
    mask = np.zeros(size[::-1], np.uint8)
    xy = np.round((project(points, camera) - 0.5) * 16).astype(np.int32)
    for tri in xy[faces]:
        cv.fillConvexPoly(mask, tri, 1, shift=4)
    return mask


def boundary(mask):
    return mask - cv.erode(mask, np.ones((3, 3), np.uint8))


def compare(a, b):
    def distance(x, y):
        d = cv.distanceTransform(1 - boundary(y), cv.DIST_L2, cv.DIST_MASK_PRECISE)
        return d[boundary(x) > 0]

    return {
        "iou": float((a & b).sum() / (a | b).sum()),
        "boundary_px": float(np.mean([distance(a, b).mean(), distance(b, a).mean()])),
    }


def grabcut(bgr, rectangle):
    """Initial matte only. Occlusions and specular regions require mask review."""
    labels = np.zeros(bgr.shape[:2], np.uint8)
    cv.setRNGSeed(7)
    cv.grabCut(bgr, labels, rectangle, None, None, 4, cv.GC_INIT_WITH_RECT)
    return np.isin(labels, (cv.GC_FGD, cv.GC_PR_FGD)).astype(np.uint8)


def reference(folder, pose, mask, landmarks):
    """Registered photo in archive metres, reviewed matte and corresponding XY pixels."""
    rgb, camera = photo(folder, pose)
    assert mask.shape == rgb.shape[:2] and mask.any()
    camera[:, :3] *= 0.001
    return camera, (mask > 0).astype(np.uint8), np.asarray(landmarks, dtype=float)


def load_view(folder, pose):
    k, rt = pinhole(pose)
    image = cv.imread(str(folder / (pose["slug"] + ".png")), cv.IMREAD_UNCHANGED)
    assert image.shape[2] == 4 and list(image.shape[1::-1]) == pose["size"]
    mask = (image[:, :, 3] >= 128).astype("uint8")
    return k @ rt, mask


def optimize(model, views, start, bounds):
    # Support distances are subpixel, continuous silhouette residuals for convex envelopes.
    # Raster metrics at every evaluation additionally cover concavities and bores.
    directions = np.arange(0, 2 * np.pi, np.pi / 32)
    normal = np.array([np.cos(directions), np.sin(directions)])
    reference = [
        (np.argwhere(boundary(mask))[:, ::-1] + 0.5) @ normal for _, mask, _ in views
    ]
    support = [x.max(axis=0) + 0.5 for x in reference]
    history = []

    def objective(x):
        vertices, faces, marks = model(x)
        residuals = []
        scores = []
        for (camera, mask, obs), target in zip(views, support):
            raster = silhouette(vertices, faces, camera, mask.shape[::-1])
            scores.append(compare(raster, mask)["iou"])
            residuals.extend(
                [
                    (project(vertices, camera) @ normal).max(axis=0) - target,
                    (project(marks, camera) - obs).ravel(),
                ]
            )
        history.append([x.tolist(), float(np.mean(scores))])
        return np.concatenate(residuals)

    result = least_squares(
        objective,
        start,
        bounds=bounds,
        loss="soft_l1",
        ftol=1e-8,
        xtol=1e-8,
        max_nfev=60,
    )
    assert result.success
    return result, history


def test(out):
    part = json.loads((out / "cad.json").read_text())["Bracket"]
    verts = np.array(part["vertices_mm"])
    faces = np.array(part["faces"])
    nominal = np.ptp(verts, axis=0)
    # Synthetic noisy annotations on tangencies of the four corner rounds and bores.
    landmarks = np.array(
        [(x, y, 8.0) for x in (-44, 44) for y in (-24, 24)]
        + [(x, 0, 8.0) for x in (-34, 34)]
    )

    def model(x):
        return verts * x / nominal, faces, landmarks * x / nominal

    rng = np.random.default_rng(42)

    def observation(pose):
        p, mask = load_view(out, pose)
        return p, mask, project(landmarks, p) + rng.normal(0, 0.15, (len(landmarks), 2))

    poses = json.loads((out / "poses.json").read_text())
    train = [observation(v) for v in poses[:-1]]
    # Segmentation test on a synthetic coloured backdrop. Alpha stays out of GrabCut.
    frame = cv.imread(str(out / "angle0.png"), cv.IMREAD_UNCHANGED)
    alpha = frame[:, :, 3:4] / 255.0
    composite = np.uint8(alpha * frame[:, :, :3] + (1 - alpha) * [70, 220, 35])
    matte = grabcut(composite, (10, 10, 460, 340))
    segmentation = compare(matte, train[0][1])
    assert segmentation["iou"] > 0.96
    cv.imwrite(str(out / "segmentation.png"), matte * 255)
    start = np.array([84.0, 56.0, 12.0])
    result, history = optimize(model, train, start, ([65, 30, 3], [125, 68, 18]))
    p, mask, obs = observation(poses[-1])

    def score(x, label):
        v, f, marks = model(x)
        render = silhouette(v, f, p, mask.shape[::-1])
        error = np.linalg.norm(project(marks, p) - obs, axis=1)
        overlay = np.full((*mask.shape, 3), (37, 27, 19), np.uint8)
        overlay[(mask & render) > 0] = (183, 168, 143)
        overlay[(mask > 0) & (render == 0)] = (41, 138, 255)
        overlay[(mask == 0) & (render > 0)] = (255, 210, 41)
        cv.imwrite(str(out / (label + ".png")), overlay)
        return dict(
            dimensions_mm=x.tolist(),
            landmark_rms_px=float(np.sqrt((error**2).mean())),
            **compare(render, mask),
        )

    before, after = score(start, "before"), score(result.x, "after")
    assert (
        after["iou"] > 0.98
        and after["boundary_px"] < 1
        and after["landmark_rms_px"] < 0.7
    )
    assert after["iou"] > before["iou"] and abs(result.x - nominal).max() < 0.22
    mirrored = verts * [-1, 1, 1]
    symmetry = float(cKDTree(verts).query(mirrored)[0].max())
    assert symmetry < 0.01
    (out / "history.json").write_text(json.dumps(history))
    return {
        "segmentation": segmentation,
        "before": before,
        "after": after,
        "truth_mm": nominal.tolist(),
        "termination": result.message,
        "evaluations": result.nfev,
        "train_iou": [history[0][1], history[-1][1]],
        "held_out": poses[-1]["slug"],
        "symmetry_mm": symmetry,
    }


if __name__ == "__main__":
    out = Path(os.environ["OUT"])
    data = test(out)
    print(data)
    (out / "fit.json").write_text(json.dumps(data, indent=2))
