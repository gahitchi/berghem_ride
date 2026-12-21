# SPDX-License-Identifier: GPL-3.0-only
"""Gate replay on the checked-in CAD revision. Compare fresh OCCT output by geometry."""

import gzip
import json
import sys
from pathlib import Path

import numpy as np


def triangles(part):
    # Compare indexed triangles without assuming the kernel's face enumeration.
    verts = np.array(part["vertices_mm"])
    return sorted(tuple(sorted(tuple(x) for x in tri)) for tri in verts[part["faces"]])


reference = json.loads(
    gzip.decompress(Path("assets/moto03-tools/cad.json.gz").read_bytes())
)
fresh = json.loads(Path(sys.argv[1]).read_text())
assert fresh.keys() == reference.keys()
for key, old in reference.items():
    new = fresh[key]
    assert new["attachments_mm"] == old["attachments_mm"]
    assert np.allclose(new["assembly_mm"], old["assembly_mm"])
    for field in ("com_mm", "volume_mm3", "mass_kg", "inertia_kg_m2"):
        assert np.allclose(
            new["properties"][field], old["properties"][field], rtol=1e-8, atol=1e-12
        )
    assert np.allclose(triangles(new), triangles(old), rtol=0, atol=1e-5)
    print(key, len(new["faces"]), "triangles and datums match the recorded fixture")
