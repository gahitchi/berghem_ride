# SPDX-License-Identifier: GPL-3.0-only
"""Shared scenery selection for zone-bound ride sessions, not collision admission."""
import math
from shapely.geometry import box

def selection(road_shape,radius,manifest,origin,*,projected=False):
    """Retain the road buffer and include the registered MVP zone in full.

    In local coordinates X is east and Z is south. Projected callers use
    east/north. Never clip a source feature or change its elevation here.
    """
    area=road_shape.buffer(radius)
    if "detailed_zone" not in manifest:
        return area,{"mode":"road_buffer","radius_m":radius}
    from geo.dbgt_inspect import load_zone
    binding=manifest["detailed_zone"]
    if not isinstance(binding,dict):
        raise ValueError("invalid zone scenery binding")
    zone,digest=load_zone(binding.get("id"))
    expected={"id":zone["id"],"manifest_sha256":digest,"reconstruction_accepted":False}
    if (binding!=expected or manifest.get("selection_bounds")!=zone["bounds"]
            or manifest.get("source_member_sha256")!=zone["source_member_sha256"]
            or manifest.get("origin_east_north_height")!=list(origin)):
        raise ValueError("zone scenery source/frame mismatch")
    if len(origin)!=3 or not all(math.isfinite(v) for v in origin):
        raise ValueError("invalid zone scenery origin")
    e0,n0,e1,n1=zone["bounds"]
    e,n,_=origin
    core=box(e0,n0,e1,n1) if projected else box(e0-e,n-n1,e1-e,n-n0)
    area=area.union(core)
    if area.is_empty or not area.is_valid:
        raise ValueError("invalid zone scenery selection")
    return area,{"mode":"registered_core_union_road_buffer","radius_m":radius,
                 "zone":expected,"selection_area_m2":float(area.area),
                 "core_area_m2":float(core.area)}
