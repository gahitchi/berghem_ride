# SPDX-License-Identifier: GPL-3.0-only
"""Explicit native-grid tile batches; never infer DTM registration."""
import argparse
import json
from pathlib import Path
import shutil
from geo.terrain_mesh import open_mosaic,read_open_tile,MOSAIC_SHA,TILE,SHAPE
from geo.archive import digest
from geo.world_mesh import publish
from geo.world_collection import assemble,MAX_MESHES,MAX_VERTICES,MAX_TRIANGLES

def batch(mosaic,receipt,tiles,output):
    if not 1<=len(tiles)<=MAX_MESHES or len(set(tiles))!=len(tiles):
        raise ValueError("invalid or duplicate tile selection")
    worst_v=worst_t=0
    for tx,ty in tiles:
        if type(tx) is not int or type(ty) is not int or min(tx,ty)<0:
            raise ValueError("invalid tile address")
        w,h=min(TILE+1,SHAPE[0]-tx*TILE),min(TILE+1,SHAPE[1]-ty*TILE)
        if min(w,h)<2:raise ValueError("tile owns no cells")
        worst_v+=w*h;worst_t+=2*(w-1)*(h-1)
    if worst_v>MAX_VERTICES or worst_t>MAX_TRIANGLES:raise ValueError("batch worst-case collection budget")
    ds=open_mosaic(mosaic,receipt)
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.mkdir()
    paths=[];rows=[]
    try:
        for tx,ty in sorted(tiles):
            data,report=read_open_tile(ds,tx,ty)
            folder=output/"tiles"/report["tile_id"]
            publish(folder,data,report);paths.append(folder)
            rows.append(dict(tile_id=report["tile_id"],mesh_sha256=report["payload_sha256"],
                manifest_sha256=digest(folder/"manifest.json"),meshed_cells=report["meshed_cells"],
                unavailable_cells=report["unavailable_cells"]))
        ds=None
        if digest(mosaic)!=MOSAIC_SHA:raise ValueError("source changed during batch")
        collection=None
        if any(r["meshed_cells"] for r in rows):
            collection=assemble(paths,output/"collection")
        result=dict(schema_version=1,source_mosaic_sha256=MOSAIC_SHA,
            explicit_native_grid_selection=True,route_registration_verified=False,
            terrain_road_fusion=False,production_admitted=False,tiles=rows,
            collection_created=collection is not None,collection_sha256=digest(output/"collection"/"collection.json") if collection else None,
            geographic_accuracy_verified=False)
        (output/"batch.json").write_text(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n")
        return result
    except BaseException:
        ds=None
        shutil.rmtree(output);raise

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mosaic",type=Path);p.add_argument("receipt",type=Path)
    p.add_argument("--tile",type=int,nargs=2,action="append",required=True,metavar=("X","Y"))
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(batch(a.mosaic,json.loads(a.receipt.read_text()),[tuple(t) for t in a.tile],a.output),sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
