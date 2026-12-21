# SPDX-License-Identifier: GPL-3.0-only
"""Calibrated pinholes, full-gate archive registration and independent metric test."""

import hashlib
import json
import os
import sqlite3
import subprocess
from pathlib import Path

import cv2 as cv
import numpy as np
import pycolmap
from PIL import Image

cv.setNumThreads(2)


def intrinsic(w, h, lens, principal=None):
    f = lens * w / 36
    cx, cy = principal or (w / 2, h / 2)
    return np.array([[f, 0, cx], [0, f, cy], [0, 0, 1.0]])


def pinhole(pose):
    # Blender local camera looks down -Z, with +Y up. CV looks down +Z, +Y down.
    r = np.diag([1, -1, -1]) @ pose["rotation_rows"]
    assert np.allclose(r @ r.T, np.eye(3), atol=1e-6) and np.linalg.det(r) > 0
    k = intrinsic(*pose["size"], pose["lens_mm_36mm_gate"], pose.get("principal_px"))
    return k, np.column_stack((r, -r @ pose["location"]))


def photo(folder, pose, distortion=None):
    path = folder / (pose["slug"] + ".jpg")
    rgb = np.asarray(Image.open(path).convert("RGB"))
    assert list(rgb.shape[1::-1]) == pose["size"]
    k, rt = pinhole(pose)
    if distortion is not None:
        rgb = cv.undistort(rgb, k, np.array(distortion))
    return rgb, k @ rt


def project(points, p):
    cam = points @ p[:, :3].T + p[:, 3]
    assert np.all(cam[:, 2] > 0)
    return cam[:, :2] / cam[:, 2:]


def register(a, b):
    # Planar correspondence only, e.g. two crops of one exposure.
    sift = cv.SIFT_create(nfeatures=1200)
    ka, da = sift.detectAndCompute(a, None)
    kb, db = sift.detectAndCompute(b, None)
    good = [
        m
        for m, n in cv.BFMatcher().knnMatch(da, db, k=2)
        if m.distance < 0.72 * n.distance
    ]
    x, y = np.float32([(ka[m.queryIdx].pt, kb[m.trainIdx].pt) for m in good]).transpose(
        1, 0, 2
    )
    h, mask = cv.findHomography(x, y, cv.RANSAC, 2)
    return h, int(mask.sum())


def archive(folder, out):
    inputs = out / "photos"
    inputs.mkdir()
    records = {}
    for pose in json.loads(Path("tools/moto01/poses.json").read_text()):
        key = pose["slug"]
        rgb, p = photo(folder, pose)
        name = key + ".jpg"
        (inputs / name).symlink_to((folder / name).resolve())
        records[key] = {
            "sha256": hashlib.sha256((folder / name).read_bytes()).hexdigest(),
            "origin_px": project(np.zeros((1, 3)), p)[0].tolist(),
        }
        if key == "side":
            gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
            # Known digital crop and resize, not an inferred 3-D camera change.
            h, inliers = register(gray, cv.resize(gray[80:1000, 120:1800], (840, 460)))
            xy = np.float32([[[300, 200], [1400, 600], [900, 800]]])
            error = float(
                np.max(
                    abs(
                        cv.perspectiveTransform(xy, h) - ((xy - [120, 80]) * 0.5 - 0.25)
                    )
                )
            )
            assert error < 1 and inliers > 25
    # Legacy registration control data, independently of any synthetic fit in this run.
    source = folder / "matched-cameras.json"
    legacy = next(v for v in json.loads(source.read_text()) if v["slug"] == "bessone")
    controls = legacy["controls"]
    points = np.array([v[1] for v in controls])[:, [1, 0, 2]] * [1, -1, 1]
    obs = np.array([v[2] for v in controls])
    pic, p = photo(folder, legacy)
    projected = project(points, p)
    errors = np.linalg.norm(projected - obs, axis=1)
    records["bessone"].update(
        control_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        legacy_control_count=len(obs),
        legacy_control_rms_px=float(np.sqrt((errors**2).mean())),
    )
    annotation = cv.cvtColor(pic, cv.COLOR_RGB2BGR)
    for a, b in zip(obs, projected):
        cv.circle(annotation, tuple(a), 4, (0, 170, 255), 1)
        cv.drawMarker(
            annotation, tuple(np.rint(b).astype(int)), (255, 235, 0), markerSize=7
        )
    cv.imwrite(str(out / "archive-registration.png"), annotation)
    db = out / "colmap.db"
    for cmd in [
        [
            "feature_extractor",
            "--image_path",
            str(inputs),
            "--FeatureExtraction.use_gpu",
            "0",
            "--FeatureExtraction.num_threads",
            "3",
            "--FeatureExtraction.max_image_size",
            "1000",
            "--SiftExtraction.max_num_features",
            "1800",
        ],
        [
            "exhaustive_matcher",
            "--FeatureMatching.use_gpu",
            "0",
            "--FeatureMatching.num_threads",
            "3",
        ],
    ]:
        subprocess.run(
            [os.environ["COLMAP"], *cmd, "--database_path", str(db)], check=True
        )
    with sqlite3.connect(db) as con:
        for name, n in con.execute(
            "select name,rows from images join keypoints using(image_id)"
        ):
            records[Path(name).stem]["features"] = n
        verified = con.execute(
            "select count(*) from two_view_geometries where rows>0"
        ).fetchone()[0]
    assert len(records) == 8 and all(v["features"] > 50 for v in records.values())
    return {
        "views": records,
        "registered_crop_inliers": inliers,
        "crop_max_px": error,
        "verified_pairs": verified,
    }


def calibrate(out):
    size = (960, 720)
    k = intrinsic(*size, 32)
    d = np.array([-0.11, 0.023, 0.001, -0.002, 0.0])
    grid = np.float32([(x * 10, y * 10, 0) for y in range(-3, 4) for x in range(-4, 5)])
    rng = np.random.default_rng(16)
    xy = []
    for i in range(14):
        r = rng.uniform(-0.45, 0.45, 3)
        t = rng.uniform([-16, -12, 150], [16, 12, 190])
        pixels = cv.projectPoints(grid, r, t, k, d)[0]
        xy.append(np.float32(pixels + rng.normal(0, 0.035, pixels.shape)))
    rms, k2, d2, _, _ = cv.calibrateCamera(
        [grid] * len(xy), xy, size, None, None, flags=cv.CALIB_FIX_K3
    )
    # Detect actual image landmarks separately from simulated subpixel observations.
    board = (
        np.kron(
            np.indices((8, 10)).sum(axis=0) % 2, np.ones((56, 56), np.uint8)
        ).astype("uint8")
        * 255
    )
    board = cv.copyMakeBorder(board, 60, 60, 60, 60, cv.BORDER_CONSTANT, value=255)
    found, pts = cv.findChessboardCornersSB(board, (9, 7))
    assert found and len(pts) == 63
    cv.drawChessboardCorners(board, (9, 7), pts, found)
    cv.imwrite(str(out / "annotations.png"), board)
    points = rng.uniform([-42, -25, -14], [42, 25, 14], (50, 3))
    extrinsics = []
    rays = []
    errors = []
    for turn in [-0.42, 0.37, 0.12]:
        pixels = cv.projectPoints(
            points, np.array([0.1, turn, 0.0]), np.array([2.0, 1.0, 170.0]), k, d
        )[0]
        pixels += rng.normal(0, 0.05, pixels.shape)
        ok, r, t = cv.solvePnP(points, pixels, k2, d2)
        assert ok
        extrinsics.append(np.column_stack((cv.Rodrigues(r)[0], t)))
        rays.append(cv.undistortPoints(pixels, k2, d2).reshape(-1, 2))
        errors.append(
            np.linalg.norm(cv.projectPoints(points, r, t, k2, d2)[0] - pixels, axis=2)
        )
    xyz = np.array(
        [pycolmap.triangulate_point(*extrinsics[:2], a, b) for a, b in zip(*rays[:2])]
    )
    # Deliberately discard scale and recover it from a single independent known span.
    unscaled = xyz / 23
    scale = np.linalg.norm(points[1] - points[0]) / np.linalg.norm(
        unscaled[1] - unscaled[0]
    )
    metric = unscaled * scale
    residual = np.sqrt(np.mean(np.sum((metric - points) ** 2, axis=1)))
    assert rms < 0.1 and residual < 0.15 and abs(k2[0, 0] - k[0, 0]) < 2
    return {
        "calibration_rms_px": rms,
        "detected_corners": len(pts),
        "focal_px": k2[0, 0],
        "true_focal_px": k[0, 0],
        "radial_k1": d2.flat[0],
        "pnp_rms_px": np.sqrt(np.mean(np.square(errors))),
        "reconstructed_points": len(metric),
        "reconstruction_rms_mm": residual,
        "scale_mm": scale,
    }


if __name__ == "__main__":
    out = Path(os.environ["OUT"])
    data = {
        "calibration": calibrate(out),
        "archive": archive(Path(os.environ["ARCHIVE"]), out),
    }
    (out / "vision.json").write_text(json.dumps(data, indent=2))
    print(data)
