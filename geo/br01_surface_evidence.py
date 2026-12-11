# SPDX-License-Identifier: GPL-3.0-only
"""Retain source pavement evidence without inventing pavement type or grip."""
def pavement_evidence(attrs):
    if not isinstance(attrs,dict):
        raise ValueError("source attributes must be a mapping")
    fields={}
    for k,v in attrs.items():
        key=k.upper()
        if key in ("AC_VEI_FON","AC_VEI_FON_D","AC_VEI_ZON","AC_VEI_LIV","AC_VEI_SED"):
            if key in fields or not isinstance(v,str) or len(v)>512:
                raise ValueError("invalid or duplicate source attribute")
            fields[key]=v
    code=fields.get("AC_VEI_FON","").strip()
    description=fields.get("AC_VEI_FON_D","").strip().casefold()
    # Legacy documented AC_VEI_FON domain. Do not normalize numeric codes,
    # guess the schema from a short value or translate unknown descriptors.
    coded={"0201":"paved","0202":"unpaved"}.get(code)
    decoded={"pavimentato":"paved","non pavimentato":"unpaved"}.get(description)
    result=coded or "unknown"
    if description and decoded!=coded:
        result="unknown"
    return {"raw_fields":fields,"visual_class_candidate":result,
            "domain":"legacy_AC_VEI_FON_0201_0202",
            "historical_schema_verified":False,"exact_surface_material_verified":False,
            "friction_calibrated":False}
