# SPDX-License-Identifier: GPL-3.0-only
"""Read-only, bounded inspection of a declared GeoPackage.
No reprojection, geometry modification or claims of surveyed accuracy.
"""
import argparse
import json
import math
from pathlib import Path
from osgeo import gdal, ogr, osr
from geo.provenance import verify

def inspect(manifest, path, max_layers=512):
    receipt = verify(manifest, path)
    ds = gdal.OpenEx(str(path), gdal.OF_VECTOR | gdal.OF_READONLY,
                     allowed_drivers=["GPKG"])
    if ds is None:
        raise ValueError("readable GeoPackage required")
    if ds.GetLayerCount() > max_layers or max_layers < 1:
        raise ValueError("layer budget exceeded")
    declared = osr.SpatialReference()
    if declared.SetFromUserInput(manifest["crs"]) != 0:
        raise ValueError("invalid declared CRS")
    if not declared.IsProjected() or abs(declared.GetLinearUnits()-1.0)>1e-9:
        raise ValueError("projected metric CRS required")
    declared.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    layers = []
    for i in range(ds.GetLayerCount()):
        layer = ds.GetLayerByIndex(i)
        defn = layer.GetLayerDefn()
        row = dict(name=layer.GetName(),
                   fields=[defn.GetFieldDefn(j).GetName() for j in range(defn.GetFieldCount())],
                   geometry_type=ogr.GeometryTypeToName(defn.GetGeomType()))
        count = layer.GetFeatureCount(0)
        row["feature_count"] = count if count>=0 else None
        row["extent"] = None
        row["crs_match"] = None
        if defn.GetGeomFieldCount():
            srs = layer.GetSpatialRef()
            if srs is None:
                raise ValueError(f"{row['name']}: unknown layer CRS")
            srs = srs.Clone()
            srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
            if not srs.IsSame(declared):
                raise ValueError(f"{row['name']}: declared CRS mismatch")
            row["crs_match"] = True
            extent = layer.GetExtent(force=0, can_return_null=True)
            if extent is not None:
                if not all(math.isfinite(x) for x in extent) or extent[0]>extent[1] or extent[2]>extent[3]:
                    raise ValueError(f"{row['name']}: invalid extent")
                row["extent"] = list(extent)
        layers.append(row)
    if not any(row["crs_match"] for row in layers):
        raise ValueError("no spatial layers")
    return dict(receipt, layers=layers, inventory_only=True,
                individual_geometries_validated=False,
                vertical_datum_independently_verified=False)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("manifest", type=Path)
    p.add_argument("source", type=Path)
    a = p.parse_args()
    try:
        print(json.dumps(inspect(json.loads(a.manifest.read_text()), a.source), sort_keys=True))
    except (ValueError, RuntimeError, OSError) as exc:
        p.exit(1, f"vector source rejected: {exc}\n")

if __name__ == "__main__":
    main()
