# SPDX-License-Identifier: GPL-3.0-only
"""Bounded terrain inspection. Never resample or infer an unknown vertical datum."""
import argparse
import json
import math
from pathlib import Path
from osgeo import gdal, osr
from geo.provenance import verify

def inspect(manifest, path, max_pixels=4_000_000):
    receipt = verify(manifest, path)
    ds = gdal.OpenEx(str(path), gdal.OF_RASTER | gdal.OF_READONLY)
    if ds is None or ds.RasterCount != 1:
        raise ValueError("one raster elevation band required")
    if ds.RasterXSize * ds.RasterYSize > max_pixels:
        raise ValueError("crop to a bounded source tile before inspection")
    srs = ds.GetSpatialRef()
    declared = osr.SpatialReference()
    if declared.SetFromUserInput(manifest["crs"]) != 0:
        raise ValueError("invalid declared CRS")
    if srs is None or not srs.IsProjected() or not srs.IsSame(declared):
        raise ValueError("raster CRS must match projected manifest CRS")
    if abs(srs.GetLinearUnits() - 1.0) > 1e-9:
        raise ValueError("metric CRS required")
    gt = ds.GetGeoTransform(can_return_null=True)
    if gt is None or not all(math.isfinite(x) for x in gt) or gt[1] <= 0 or gt[5] >= 0 or gt[2] != 0 or gt[4] != 0:
        raise ValueError("north-up affine raster required")
    band = ds.GetRasterBand(1)
    if band.GetUnitType().lower() not in ("m", "metre", "meter"):
        raise ValueError("explicit metric elevation unit required")
    if band.GetScale() not in (None, 1.0) or band.GetOffset() not in (None, 0.0):
        raise ValueError("scaled raster not supported")
    import numpy as np
    a = band.ReadAsArray()
    valid = np.isfinite(a) & (band.GetMaskBand().ReadAsArray() != 0)
    if not valid.all():
        raise ValueError("missing or nonfinite elevation cells")
    return dict(receipt, width=ds.RasterXSize, height=ds.RasterYSize,
                geotransform=list(gt), minimum_m=float(a.min()), maximum_m=float(a.max()),
                sample_reference="pixel_center", raster_inspected=True,
                vertical_datum_independently_verified=False)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("manifest", type=Path)
    p.add_argument("source", type=Path)
    a = p.parse_args()
    try:
        print(json.dumps(inspect(json.loads(a.manifest.read_text()), a.source), sort_keys=True))
    except (ValueError, OSError, RuntimeError) as e:
        p.exit(1, f"terrain rejected: {e}\n")
if __name__ == "__main__":
    main()
