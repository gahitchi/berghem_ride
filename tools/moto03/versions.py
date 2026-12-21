# SPDX-License-Identifier: GPL-3.0-only
import importlib.metadata as md
import sys
from importlib import import_module
from pathlib import Path

mode = sys.argv[1]
for pin in Path(__file__).with_name(mode + ".txt").read_text().splitlines():
    name, expected = pin.split("==")
    found = md.version(name)
    print(name, found)
    assert found == expected, pin
modules = (
    ["cv2", "numpy", "pycolmap", "scipy.optimize", "trimesh", "PIL.Image"]
    if mode == "vision"
    else ["build123d", "OCP.BRepGProp"]
)
for module in modules:
    import_module(module)
