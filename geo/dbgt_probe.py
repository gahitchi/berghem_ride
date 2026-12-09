# SPDX-License-Identifier: GPL-3.0-only
"""Resolve the municipal DBGT package using the official regional index.
No inferred zip URL or unbounded province download.
"""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlencode, urlsplit, unquote, urlunsplit
from geo.source_probe import fetch
from geo.archive import inventory

INDEX="https://www.cartografia.servizirl.it/arcgis1/rest/services/territorio/DBGT_Download_Vettoriali/MapServer/2/query"
QUERY=INDEX+"?"+urlencode({"where":"COD_ISTATN IN ('016024','16024')",
    "outFields":"NOME_COM,COD_ISTATN,COD_PRO,NOME_PRO,DOWNLOAD,ANNO,ANNO_RIL_AGG",
    "returnGeometry":"false","f":"json"})
def select(data):
    if not isinstance(data,dict) or data.get("error") or data.get("exceededTransferLimit"):
        raise ValueError("invalid or incomplete index response")
    features=data.get("features")
    if not isinstance(features,list) or len(features)!=1:
        raise ValueError("expected exactly one municipal record")
    a=features[0]["attributes"]
    if str(a.get("COD_ISTATN","")).zfill(6)!="016024" or str(a.get("NOME_COM","")).strip().casefold()!="bergamo":
        raise ValueError("wrong municipality")
    return {k:a.get(k) for k in ("COD_ISTATN","NOME_COM","COD_PRO","NOME_PRO","ANNO","ANNO_RIL_AGG","DOWNLOAD")}

def download_url(raw):
    if not isinstance(raw,str) or len(raw)>1024:
        raise ValueError("missing package link")
    p=urlsplit(raw.strip())
    host=p.hostname or ""
    if (p.scheme not in ("https","http") or p.username or p.password or p.port not in (None,443)
            or not any(host==d or host.endswith("."+d) for d in ("regione.lombardia.it","servizirl.it"))):
        raise ValueError("unapproved download host")
    name=unquote(p.path.rsplit("/",1)[-1]).casefold()
    if not re.fullmatch(r"(?:com_)?bergamo\.zip",name):
        raise ValueError("not a directly identified municipal Bergamo ZIP")
    if p.query or p.fragment:
        raise ValueError("unexpected package URL query")
    return urlunsplit(("https",p.netloc,p.path,"",""))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    r={"query":QUERY,"index_retrieved":False,"archive_acquired":False,
       "geometry_validated":False,"world_compiler_admitted":False}
    try:
        raw=a.output/"index.json"
        fetch(QUERY,raw,2*1024*1024,60)
        r["index_retrieved"]=True
        r["municipality"]=select(json.loads(raw.read_text()))
        r["source_url"]=download_url(r["municipality"]["DOWNLOAD"])
        archive=a.output/"bergamo-dbgt.zip"
        fetch(r["source_url"],archive,512*1024*1024,240)
        inv=inventory(archive)
        if not any(x["name"].rsplit("/",1)[-1].casefold()=="dbgt.gpkg" for x in inv["members"]):
            raise ValueError("archive has no dbgt.gpkg")
        r.update(inv)
        r["downloaded_bytes"]=archive.stat().st_size
        r["archive_acquired"]=True
    except Exception as e:
        r["error"]=f"{type(e).__name__}: {e}"
    finally:
        (a.output/"receipt.json").write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
        print(json.dumps(r,sort_keys=True))
    return 0 if r["archive_acquired"] else 1
if __name__=="__main__":
    raise SystemExit(main())
