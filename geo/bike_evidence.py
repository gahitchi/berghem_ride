# SPDX-License-Identifier: GPL-3.0-only
"""Compare nominal observations without treating cross-market agreement as calibration."""
import argparse
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

def tire_dimensions(marking):
    import re
    match=re.fullmatch(r"([0-9]{2,3})/([0-9]{2,3})-([0-9]{2})",marking)
    if not match:
        raise ValueError("unsupported tire marking")
    width,aspect,rim=map(int,match.groups())
    if not (50<=width<=350 and 20<=aspect<=100 and 8<=rim<=26):
        raise ValueError("implausible tire marking")
    return dict(nominal_width_m=width/1000,nominal_sidewall_m=width*aspect/100000,
                rim_bead_diameter_m=rim*0.0254,
                nominal_unloaded_radius_m=rim*0.0254/2+width*aspect/100000,
                measured_loaded_radius_m=None)

def canonical(value):
    if isinstance(value,bool) or isinstance(value,str):
        return json.dumps(value,ensure_ascii=False)
    if isinstance(value,(int,float)) and math.isfinite(value):
        return format(value,".12g")
    raise ValueError("unsupported or nonfinite observation")

def audit(data):
    if data.get("schema_version")!=1 or data.get("admission") is not False:
        raise ValueError("unsupported or admitted evidence catalogue")
    observations=data.get("observations")
    if not isinstance(observations,list) or not 1<=len(observations)<=128:
        raise ValueError("invalid observation count")
    fields={}
    for i,obs in enumerate(observations):
        src=urlsplit(obs["source"])
        if src.scheme!="https" or not src.netloc or not obs["scope"].strip():
            raise ValueError("missing observation provenance")
        if obs["status"] not in {"provisional_not_admitted","exclude_from_target_calibration_until_variant_reconciled"}:
            raise ValueError("invalid observation status")
        for key,value in obs["values"].items():
            v=canonical(value)
            fields.setdefault(key,{}).setdefault(v,[]).append(i)
    agreements={k:next(iter(v)) for k,v in fields.items() if len(v)==1 and len(next(iter(v.values())))>1}
    conflicts={k:[{"value":v,"observation_indices":idx} for v,idx in values.items()]
               for k,values in fields.items() if len(values)>1}
    nominal={}
    for key in ("front_tire","rear_tire"):
        if key in agreements:
            nominal[key]=tire_dimensions(json.loads(agreements[key]))
    return dict(observation_count=len(observations),observed_parameter_count=len(fields),
                cross_source_nominal_agreements=agreements,discrepancies=conflicts,
                nominal_tire_geometry=nominal,variant_verified=False,
                simulation_admitted=False,full_torque_curve_verified=False,
                unresolved=data["unresolved"])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("catalogue",type=Path)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    result=audit(json.loads(a.catalogue.read_text()))
    content=json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n"
    if a.output:a.output.write_text(content)
    print(content,end="")
if __name__=="__main__":
    main()
