# SPDX-License-Identifier: GPL-3.0-only
"""Explicit geographic composition blockers; never accepts a boolean as proof."""
import argparse
import json
from pathlib import Path
from geo.world_collection import DTM,DBGT,read_bounded,sha256
MAX_EVIDENCE_BYTES=4*1024*1024
REQUIRED=(
    "terrain_horizontal_crs_source_document",
    "terrain_vertical_datum_source_document",
    "road_vertical_datum_source_document",
    "verified_horizontal_operation",
    "verified_vertical_operation",
    "independent_control_accuracy_report",
    "per_feature_vertical_level_evidence",
    "road_interior_height_and_transition_evidence",
    "source_reuse_rights_review",
)
def inspect(evidence):
    if evidence.get("dtm_mosaic_sha256")!=DTM or evidence.get("dbgt_member_sha256")!=DBGT:
        raise ValueError("evidence source identity mismatch")
    # Record declarations, not independently verified evidence. This revision
    # intentionally has no geographic admission implementation.
    declarations=evidence.get("declarations",{})
    if not isinstance(declarations,dict):raise ValueError("invalid declarations")
    missing=[];present=[]
    for k in REQUIRED:
        v=declarations.get(k)
        if isinstance(v,str) and v.strip():present.append(k)
        else:missing.append(k)
    return dict(schema_version=1,missing_declarations=missing,
        declared_not_verified=present,geographic_composition_allowed=False,
        production_admitted=False,reason="source-specific registration and level evidence require independent review; no geographic compiler admission in this revision")
def main():
    p=argparse.ArgumentParser();p.add_argument("evidence",type=Path)
    a=p.parse_args()
    raw=read_bounded(a.evidence,MAX_EVIDENCE_BYTES)
    result=inspect(json.loads(raw));result["evidence_sha256"]=sha256(raw)
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    return 1
if __name__=="__main__":raise SystemExit(main())
