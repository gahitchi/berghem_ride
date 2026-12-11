#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Package an authenticated regional inspection GLB into one offline HTML file."""
import argparse
import base64
import hashlib
import html
import json
from pathlib import Path
import struct

DBGT="48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e"
DTM="6ff0d37eb80582a32f3fe0b51ec404f114cdcd76e6d94a5b2868332a0b72f291"
ROOT=Path(__file__).resolve().parents[2]


def bounded(path,limit):
    with path.open("rb") as f:raw=f.read(limit+1)
    if not 0<len(raw)<=limit:raise ValueError("file budget: "+str(path))
    return raw


def digest(raw):return hashlib.sha256(raw).hexdigest()


def build(inspection,bundle,output,commit):
    receipt=json.loads(bounded(inspection/"receipt.json",16*1024*1024))
    if (receipt.get("scope")!="regional_dbgt_visual_inspection_only"
            or receipt.get("source_member_sha256")!=DBGT
            or receipt.get("production_admitted") is not False
            or receipt.get("terrain_road_fusion") is not False
            or receipt.get("gameplay_verified") is not False):
        raise ValueError("regional inspection identity rejected")
    terrain=receipt.get("terrain")
    if terrain is not None and (terrain.get("source_archive_sha256")!=DTM
            or terrain.get("collision_enabled") is not False or terrain.get("terrain_road_fusion") is not False):
        raise ValueError("terrain source or admission mismatch")
    raw=bounded(inspection/"map.glb",48*1024*1024)
    if digest(raw)!=receipt["artifacts"]["map.glb"]:
        raise ValueError("GLB digest mismatch")
    if len(raw)<20 or struct.unpack_from("<4sII",raw)!=(b"glTF",2,len(raw)):
        raise ValueError("invalid GLB header")
    script=bounded(bundle,4*1024*1024).decode("utf-8")
    # Keep any JS string containing an HTML closing-script sequence inside the script.
    import re
    script=re.sub(r"</script",lambda m:r"<\/"+m.group(0)[2:],script,flags=re.I)
    template=(ROOT/"tools/mobile-map/viewer.html").read_text()
    markers=("/* MAP_DATA */","/* VIEWER_BUNDLE */","<!-- SOURCE_INFO -->")
    if any(template.count(k)!=1 for k in markers):raise ValueError("template marker")
    source=f"Selection EPSG:7791 {receipt['selection_bounds']}; DBGT member SHA-256 {DBGT}; "
    source+=("DTM 2013 archive SHA-256 "+DTM+"; " if terrain is not None else "Terrain not included; ")
    source+="GLB SHA-256 "+digest(raw)+"; code commit "+commit+"."
    document=template.replace(markers[0],base64.b64encode(raw).decode("ascii")).replace(markers[1],script).replace(markers[2],html.escape(source))
    output.mkdir(parents=True,exist_ok=False)
    result=output/"BergamoRide-mobile.html"
    result.write_text(document,encoding="utf-8")
    # Separate data terms and corresponding-source link; generated data never
    # becomes a tracked Git file or part of the production world.
    notice=f"""BergamoRide mobile regional inspection
Source code: https://github.com/gahitchi/berghem_ride/tree/{commit}
Viewer code GPL-3.0-only; bundled Three.js MIT (notice included).
Map geometry: derived from Regione Lombardia Database Geo-Topografico (DBGT)
https://www.geoportale.regione.lombardia.it/metadati?_detailSheetMetadata_WAR_gptmetadataportlet_identifier=r_lombar%3A0092b7ba-c697-433b-b5f2-9f9d9b8694e3
Optional 2013 DTM: Comune di Bergamo / Regione Lombardia
https://www.dati.lombardia.it/d/j5ii-5h6k
Both CC BY 4.0: https://creativecommons.org/licenses/by/4.0/
Changes: selected region, transformed to local coordinates, triangulated and colored; independent terrain not fused.
{source}
Inspection only; geographic accuracy, registration and production admission remain unverified.
Open BergamoRide-mobile.html in a WebGL2-capable browser. No network required after extraction.
"""
    (output/"README.txt").write_text(notice)
    (output/"LICENSE-GPL-3.0.txt").write_bytes((ROOT/"LICENSE").read_bytes())
    summary={"scope":"offline_mobile_regional_inspection","source_commit":commit,
             "source_member_sha256":DBGT,"terrain_archive_sha256":DTM if terrain is not None else None,
             "selection_bounds":receipt["selection_bounds"],"glb_sha256":digest(raw),
             "html_sha256":digest(result.read_bytes()),"html_bytes":result.stat().st_size,
             "terrain_present":terrain is not None,"production_admitted":False,
             "gameplay_verified":False,"source_license":"CC-BY-4.0","viewer_license":"GPL-3.0-only",
             "geographic_accuracy_verified":False,"terrain_alignment_verified":False}
    (output/"receipt.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    print(json.dumps(summary,allow_nan=False))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("inspection",type=Path);p.add_argument("bundle",type=Path)
    p.add_argument("output",type=Path);p.add_argument("--commit",required=True)
    a=p.parse_args();build(a.inspection,a.bundle,a.output,a.commit)
