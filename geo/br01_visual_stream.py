# SPDX-License-Identifier: GPL-3.0-only
"""Package visual-only session overlays without duplicating collision geometry."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile
from geo.br01_inspect import collect
from geo.regional_spatial import pack
from geo.world_mesh import sha256
from geo.world_collection import read_bounded

def eligible(groups,keep_buildings=False,terrain=False):
    allowed={"walls","retaining"}
    if not keep_buildings:allowed.add("buildings")
    if terrain:allowed.add("terrain")
    return {k:g for k,g in groups.items() if k in allowed and g}

def build(road,keep_buildings=False,terrain=False):
    m,groups,_,_,hashes,omissions=collect(road)
    groups=eligible(groups,keep_buildings,terrain)
    if not groups:
        raise ValueError("no eligible scenery; keep original resident overlays")
    building_mask_sha=None
    if terrain:
        if "terrain" not in groups:raise ValueError("requested terrain rejected or absent")
        raw=read_bounded(road/"terrain"/"terrain.json",4*1024*1024)
        if sha256(raw)!=hashes["terrain"]:raise ValueError("terrain manifest changed")
        building_mask_sha=json.loads(raw).get("buildings_manifest_sha256")
    # Terrain mask remains bound to its exact source overlays.
    binding={"road_payload_sha256":m["payload_sha256"],
             "overlay_manifest_sha256":{k:hashes[k] for k in sorted(groups)},
             "pedestrian_manifest_sha256":hashes.get("pedestrian"),
             "terrain_buildings_manifest_sha256":building_mask_sha,
             "keep_buildings_resident":keep_buildings,
             "omissions":omissions}
    output=road/"stream"
    if output.exists():raise ValueError("stream output exists")
    stage=Path(tempfile.mkdtemp(prefix=".ride-stream-",dir=road))
    try:
        # Keep the existing compiler atomic publication contract.
        result=pack(stage/"package",groups,m["origin_east_north_height"],
                    m.get("source_archive_sha256"),ride_binding=binding)
        if output.exists():raise ValueError("stream output appeared")
        (stage/"package").rename(output)
        return result
    finally:
        shutil.rmtree(stage)

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("road",type=Path)
    a.add_argument("--keep-buildings",action="store_true")
    a.add_argument("--terrain",action="store_true")
    args=a.parse_args()
    print(json.dumps(build(args.road,args.keep_buildings,args.terrain),sort_keys=True))
if __name__=="__main__":
    main()
