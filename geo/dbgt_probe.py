# SPDX-License-Identifier: GPL-3.0-only
"""Resolve the municipal DBGT package using the official regional index.
No inferred zip URL or unbounded province download.
"""
import argparse
import json
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile
from urllib.parse import urlencode, urlsplit, unquote, urlunsplit, parse_qsl
from geo.source_probe import fetch
from geo.archive import inventory, validate_member

PINNED_MEMBER_SHA256="48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e"
ARCHIVE_LIMIT=512*1024*1024
MEMBER_LIMIT=768*1024*1024
# A full prior transfer was 201892879 bytes; the failed run received
# 190170739 bytes in 240 seconds. Bound two fresh attempts, no range assumption.
TRANSFER_SECONDS=480
TRANSIENT_CURL_CODES={5,6,7,18,28,52,55,56,92}

def verify_pinned_archive(path,expected=PINNED_MEMBER_SHA256):
    path=Path(path)
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=ARCHIVE_LIMIT:
        raise ValueError("invalid pinned archive file or size")
    with zipfile.ZipFile(path) as z:
        matches=[i for i in z.infolist() if i.filename=="dbgt.gpkg"]
        if len(matches)!=1:
            raise ValueError("pinned member must exist uniquely")
        info=matches[0]
        validate_member(info)
        if not 0<info.file_size<=MEMBER_LIMIT:
            raise ValueError("pinned member size outside budget")
        h=hashlib.sha256();total=0
        with z.open(info) as src:
            for chunk in iter(lambda:src.read(1024*1024),b""):
                total+=len(chunk)
                if total>MEMBER_LIMIT or total>info.file_size:
                    raise ValueError("pinned member exceeds budget")
                h.update(chunk)
        if total!=info.file_size or h.hexdigest()!=expected:
            raise ValueError("pinned DBGT member checksum mismatch")
    result=inventory(path)
    result.update(source_member="dbgt.gpkg",source_member_sha256=h.hexdigest(),
                  source_member_bytes=total,downloaded_bytes=path.stat().st_size,
                  pinned_member_verified=True)
    return result

def acquire_pinned(url,archive,attempts,expected=PINNED_MEMBER_SHA256,transfer=fetch):
    """Reuse a verified local archive or atomically publish a verified download.
    A corrupt cache or changed source is a hard failure, not a retry.
    """
    archive=Path(archive)
    if archive.exists() or archive.is_symlink():
        result=verify_pinned_archive(archive,expected)
        result["archive_reused"]=True
        return result
    for attempt in range(1,3):
        with tempfile.TemporaryDirectory(prefix=".dbgt-transfer-",dir=archive.parent) as temp:
            path=Path(temp)/"download.zip"
            row={"attempt":attempt,"timeout_seconds":TRANSFER_SECONDS}
            attempts.append(row)
            try:
                transfer(url,path,ARCHIVE_LIMIT,TRANSFER_SECONDS)
            except subprocess.CalledProcessError as e:
                row.update(status="transfer_failed",curl_exit=e.returncode,
                           bytes_received=path.stat().st_size if path.is_file() else 0)
                if attempt==1 and e.returncode in TRANSIENT_CURL_CODES:
                    continue
                raise
            row["bytes_received"]=path.stat().st_size if path.is_file() else 0
            try:
                result=verify_pinned_archive(path,expected)
            except (ValueError,OSError,zipfile.BadZipFile,RuntimeError):
                row["status"]="verification_failed"
                raise
            # A completed archive appears only after full member verification.
            # Do not replace an archive concurrently written by another process.
            os.link(path,archive)
            row["status"]="verified"
            result["archive_reused"]=False
            return result
    raise RuntimeError("unreachable acquisition state")

PINNED_PACKAGE_URL="https://www.geoportale.regione.lombardia.it/rlregis_download/service/package?dbId=514&cod=16024"
INDEX="https://www.cartografia.servizirl.it/arcgis1/rest/services/territorio/DBGT_Download_Vettoriali/MapServer/2/query"
FIELDS=("COD_ISTATN","NOME_COM","COD_PRO","NOME_PRO","ANNO","ANNO_RIL_AGG","DOWNLOAD","BELFIORE")
QUERY=INDEX+"?"+urlencode({"where":"COD_ISTATN IN ('03016024','016024','16024') OR UPPER(NOME_COM) = 'BERGAMO'",
    "outFields":",".join(FIELDS),
    "returnGeometry":"false","f":"json"})
def candidates(data):
    features=data.get("features") if isinstance(data,dict) else None
    if not isinstance(features,list):
        return {"response_keys":sorted(data) if isinstance(data,dict) else [],"error":data.get("error") if isinstance(data,dict) else None}
    return {"feature_count":len(features),"exceeded_transfer_limit":data.get("exceededTransferLimit",False),
            "records":[{k:a.get(k) for k in FIELDS} for feature in features[:20]
                       if isinstance(feature,dict) and isinstance((a:=feature.get("attributes")),dict)]}
def select(data):
    if not isinstance(data,dict) or data.get("error") or data.get("exceededTransferLimit"):
        raise ValueError("invalid or incomplete index response")
    features=data.get("features")
    if not isinstance(features,list) or not 1<=len(features)<=20:
        raise ValueError("unexpected municipality candidate count")
    matches=[]
    for feature in features:
        a=feature["attributes"]
        code=str(a.get("COD_ISTATN","")).strip()
        name=str(a.get("NOME_COM","")).strip().casefold()
        identity=code.zfill(6)=="016024"
        if code=="03016024":
            identity=str(a.get("BELFIORE","")).strip().upper()=="A794" and str(a.get("COD_PRO","")).strip().zfill(3)=="016"
        if identity and name=="bergamo":
            matches.append({k:a.get(k) for k in FIELDS})
    if len(matches)!=1:
        raise ValueError("expected exactly one identity-verified municipal record")
    return matches[0]

def download_url(raw):
    if not isinstance(raw,str) or len(raw)>1024:
        raise ValueError("missing package link")
    p=urlsplit(raw.strip())
    host=p.hostname or ""
    if (p.scheme not in ("https","http") or p.username or p.password or p.port not in (None,443)
            or not any(host==d or host.endswith("."+d) for d in ("regione.lombardia.it","servizirl.it"))):
        raise ValueError("unapproved download host")
    if host=="www.geoportale.regione.lombardia.it" and p.path=="/rlregis_download/service/package":
        if p.scheme!="https" or p.fragment or sorted(parse_qsl(p.query,keep_blank_values=True))!=[("cod","16024"),("dbId","514")]:
            raise ValueError("unapproved municipal package selector")
        return urlunsplit(("https",p.netloc,p.path,urlencode({"dbId":"514","cod":"16024"}),""))
    name=unquote(p.path.rsplit("/",1)[-1]).casefold()
    if not re.fullmatch(r"(?:com_)?bergamo\.zip",name):
        raise ValueError("not a directly identified municipal Bergamo ZIP")
    if p.query or p.fragment:
        raise ValueError("unexpected package URL query")
    return urlunsplit(("https",p.netloc,p.path,"",""))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--pinned",action="store_true",help="Require exact existing compiler member hash; reuse verified local archive")
    p.add_argument("--known-package",action="store_true",help="Use previously observed official package selector; requires pinned member verification")
    a=p.parse_args()
    if a.known_package and not a.pinned:p.error("--known-package requires --pinned")
    a.output.mkdir(parents=True,exist_ok=True)
    r={"query":QUERY,"index_retrieved":False,"archive_acquired":False,
       "geometry_validated":False,"world_compiler_admitted":False}
    try:
        archive=a.output/"bergamo-dbgt.zip"
        if a.known_package:
            r["source_url"]=download_url(PINNED_PACKAGE_URL)
            r["source_resolution"]="previously_observed_official_selector_pinned_member_only"
        else:
            raw=a.output/"index.json"
            fetch(QUERY,raw,2*1024*1024,60)
            r["index_retrieved"]=True
            data=json.loads(raw.read_text())
            r["index_candidates"]=candidates(data)
            r["municipality"]=select(data)
            r["source_url"]=download_url(r["municipality"]["DOWNLOAD"])
            r["source_resolution"]="live_index"
        if a.pinned:
            r["pinned_member_required"]=PINNED_MEMBER_SHA256
            r["transfer_attempts"]=[]
            r.update(acquire_pinned(r["source_url"],archive,r["transfer_attempts"]))
        else:
            fetch(r["source_url"],archive,ARCHIVE_LIMIT,240)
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
