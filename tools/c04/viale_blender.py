# SPDX-License-Identifier: GPL-3.0-only
"""Review cameras in the same right, -out, up frame as the station authoring scene."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

dest = Path(sys.argv[-1]).resolve()
dest.mkdir(exist_ok=False)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.resolution_percentage = 100
result = {}


def fit(name, file, start, controls):
    bpy.ops.object.camera_add()
    cam = scene.camera = bpy.context.object
    cam.name = name
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.show_background_images = True
    photo = cam.data.background_images.new()
    photo.image = bpy.data.images.load(str(dest.parent / "refs" / file))
    photo.display_depth = "FRONT"
    photo.alpha = 0.48
    w, h = photo.image.size
    scene.render.resolution_x, scene.render.resolution_y = w, h
    targets = np.array(controls)[:, 3:]

    def project(p):
        x, d, y, yaw, pitch, roll, f = p
        cam.location = (x, -d, y)
        cam.rotation_euler = (np.pi / 2 + pitch, roll, yaw)
        cam.data.lens = f * 36 / w
        bpy.context.view_layer.update()
        uv = [world_to_camera_view(scene, cam, Vector(row[:3])) for row in controls]
        return np.array([[u.x * w, (1 - u.y) * h] for u in uv])

    def residual(p):
        return np.r_[
            (project(p) - targets).ravel(),
            (p[2] - start[2]) * 9,
            (p[1] - start[1]) * 2,
            p[5] * 80,
        ]

    p = np.array(start, dtype=float)
    for _ in range(24):
        e = residual(p)
        jac = np.column_stack(
            [
                (residual(p + dp) - e) / dp.max()
                for dp in np.diag([0.01, 0.01, 0.01, 0.0003, 0.0003, 0.0003, 0.2])
            ]
        )
        p -= np.linalg.lstsq(jac, e, rcond=None)[0] * 0.7
    errors = np.linalg.norm(project(p) - targets, axis=1)
    result[name] = {
        "photo": file,
        "pixels": [w, h],
        "params": p.tolist(),
        "controls": controls,
        "rms_px": float(np.sqrt(np.mean(errors**2))),
        "errors_px": errors.tolist(),
    }
    print(name, p, errors)


if "--mura" in sys.argv:
    # Coordinates are metres in each facade frame (right, inward, up).
    fit(
        "marble",
        "6.jpg",
        [0, 20, 0.6, 0, 0.29, 0, 600],
        [
            (-10.55, -0.5, 0.15, 44, 529),
            (10.55, -0.5, 0.15, 731, 509),
            (-10.9, -0.9, 9.55, 51, 222),
            (10.9, -0.9, 9.55, 733, 229),
            (-8.4, -0.35, 14.1, 135, 80),
            (8.4, -0.35, 14.1, 647, 88),
            (0, -1.32, 15.46, 395, 38),
            (0, -1, 11.74, 398, 167),
            (0, -0.26, 4.89, 396, 379),
            (-6.5, -0.27, 2.64, 183, 446),
            (6.5, -0.27, 2.64, 604, 444),
            (0, -0.64, 8.18, 397, 277),
        ],
    )
    fit(
        "vaults",
        "7.jpg",
        [-14, 21, 4, -0.58, 0.08, 0, 680],
        [
            (-10.55, 0, 9, 229, 232),
            (10.55, 0, 9, 631, 287),
            (0, 0, 12.58, 484, 178),
            (-6.55, 0, 4.27, 331, 374),
            (0, 0, 4.89, 462, 364),
            (6.55, 0, 4.27, 535, 377),
            (-9.16, 0, 2.1, 266, 429),
            (-3.95, 0, 2.1, 386, 425),
            (1.95, 0, 3.34, 497, 395),
            (-10.55, 6.12, 9.55, 126, 236),
            (-8.4, 6.47, 14.1, 206, 88),
        ],
    )
    fit(
        "alessandro",
        "3.jpg",
        [0, 22, 1.75, 0, 0.13, 0, 650],
        [
            (-10.28, -0.16, 0.6, 114, 497),
            (10.28, -0.16, 0.6, 746, 492),
            (-10.28, -0.4, 7, 114, 282),
            (10.28, -0.4, 7, 744, 284),
            (-10.28, -0.17, 10.5, 116, 154),
            (10.28, -0.17, 10.5, 747, 155),
            (0, -0.47, 11.63, 432, 119),
            (0, -0.72, 9.05, 433, 212),
            (-5.85, -0.2, 10, 252, 181),
            (5.85, -0.2, 10, 620, 181),
            (0, -0.26, 5.2, 432, 366),
            (-5.44, -0.22, 3.5, 251, 431),
            (5.38, -0.22, 3.5, 620, 431),
        ],
    )
else:
    # Controls on the silhouette, cornice and arch springing. The central opening
    # is deliberately wider than the photograph for the qualified riding envelope.
    fit(
        "gate",
        "g3.jpg",
        [0, 18, 0.4, 0, 0.24, 0, 550],
        [
            (-8.44, -0.7, 0, 148, 468),
            (8.44, -0.7, 0, 708, 464),
            (-8.8, -0.94, 7.13, 168, 239),
            (8.8, -0.94, 7.13, 694, 242),
            (-7.82, -0.61, 9.98, 195, 146),
            (7.82, -0.61, 9.98, 658, 150),
            (0, -0.85, 11.37, 429, 109),
            (0, -0.75, 4.10, 427, 342),
            (-5.34, -0.75, 3.36, 261, 392),
            (5.34, -0.75, 3.36, 593, 393),
            (0, -0.85, 8.66, 430, 207),
        ],
    )
    fit(
        "villa",
        "l1.jpg",
        [0, 19, -9, 0, 0.58, 0, 550],
        [
            (-7.65, -0.66, 4.5, 209, 326),
            (-3.66, -0.66, 4.5, 308, 328),
            (0.33, -0.66, 4.5, 408, 330),
            (4.32, -0.66, 4.5, 508, 331),
            (-7.65, -0.66, 0.51, 201, 401),
            (0.33, -0.66, 0.51, 407, 414),
            (-7.39, 1.54, 8, 262, 263),
            (0.55, 1.54, 8, 417, 264),
            (8.49, 1.54, 8, 579, 264),
            (-10.72, 1.0, 11.61, 195, 222),
            (11.44, 1.0, 11.61, 633, 224),
            (8.23, -6.41, 13.66, 680, 98),
        ],
    )
(dest / "fits.json").write_text(json.dumps(result, indent=2) + "\n")
bpy.ops.wm.save_as_mainfile(filepath=str(dest / "match.blend"))
