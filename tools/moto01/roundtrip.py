# SPDX-License-Identifier: GPL-3.0-only
import runpy
from pathlib import Path

import bpy as b

s = b.context.scene
for o in list(s.objects):
    if o.type not in ("LIGHT", "CAMERA"):
        b.data.objects.remove(o, do_unlink=True)
b.ops.import_scene.gltf(filepath=str(Path("assets/moto01/ZT125-U.glb").resolve()))
runpy.run_path("tools/moto01/render.py")
