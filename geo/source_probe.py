# SPDX-License-Identifier: GPL-3.0-only
"""Acquire the explicitly named municipal DTM distribution from portal metadata.
A successful probe inventories archive bytes, never asserts geometric accuracy.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import quote
from geo.archive import inventory

HOST = "https://www.dati.lombardia.it"
VIEW = "j5ii-5h6k"
EXPECTED = "comune_bergamo_modello_digitale_del_terreno_dtm.zip"
# Observed in the official portal response for VIEW, 2026-12-09.
PORTAL_FILENAME = "DTM_ComBG.zip"

def normalized_filename(name):
    if not isinstance(name, str) or "/" in name or "\\" in name:
        return None
    return re.sub(r"[ _-]+", "_", name.strip().casefold())

def metadata_summary(meta):
    fields = ("id", "name", "displayType", "viewType", "blobFilename",
              "blobId", "blobMimeType", "blobFileSize")
    result = {k: meta[k] for k in fields if k in meta}
    result["top_level_keys"] = sorted(meta)
    nested = meta.get("metadata") or {}
    result["metadata_keys"] = sorted(nested)
    result["attachments"] = [
        {k: item[k] for k in ("name", "filename", "assetId", "blobId") if k in item}
        for item in nested.get("attachments", []) if isinstance(item, dict)]
    return result

def distribution(meta):
    if meta.get("id") != VIEW:
        raise ValueError("unexpected portal dataset identity")
    options = []
    def add(filename, asset, blob, primary=False):
        if normalized_filename(filename) not in {normalized_filename(EXPECTED), normalized_filename(PORTAL_FILENAME)}:
            return
        ident = asset or blob
        if not isinstance(ident,str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,256}",ident) or ident in (".",".."):
            raise ValueError("invalid distribution identifier")
        if primary and meta.get("displayType") == "blob":
            # Socrata file datasets have their own dataset-level download route.
            mime = meta.get("blobMimeType", "").split(";", 1)[0].strip().lower()
            if mime != "application/zip":
                raise ValueError("primary distribution is not declared ZIP")
            options.append(f"{HOST}/download/{VIEW}/application/zip")
        elif asset:
            options.append(f"{HOST}/api/views/{VIEW}/files/{quote(ident,safe='')}?download=true&filename={quote(filename,safe='')}")
        else:
            options.append(f"{HOST}/api/assets/{quote(ident,safe='')}?download=true")
    add(meta.get("blobFilename"),None,meta.get("blobId"),primary=True)
    for item in (meta.get("metadata") or {}).get("attachments",[]):
        add(item.get("filename"),item.get("assetId"),item.get("blobId"))
    options = sorted(set(options))
    if len(options)!=1:
        raise ValueError("expected exactly one named DTM archive in metadata")
    return options[0]

def fetch(url, path, limit, seconds):
    subprocess.run(["curl","--fail","--silent","--show-error","--location",
                    "--proto","=https","--proto-redir","=https","--connect-timeout","15",
                    "--max-time",str(seconds),"--max-filesize",str(limit),
                    "--output",str(path),url],check=True)
    if path.stat().st_size>limit:
        raise ValueError("download exceeds budget")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    metadata=a.output/"portal.json"
    archive=a.output/EXPECTED
    receipt=a.output/"receipt.json"
    r={"dataset":VIEW,"geometry_validated":False,"archive_acquired":False}
    try:
        fetch(f"{HOST}/api/views/{VIEW}.json",metadata,2*1024*1024,60)
        meta=json.loads(metadata.read_text())
        r["portal_metadata_acquired"]=True
        r["title"]=meta.get("name")
        r["portal_distribution_metadata"]=metadata_summary(meta)
        r["source_url"]=distribution(meta)
        fetch(r["source_url"],archive,512*1024*1024,240)
        if meta.get("blobId") and normalized_filename(meta.get("blobFilename")) in {normalized_filename(EXPECTED), normalized_filename(PORTAL_FILENAME)}:
            declared_bytes = meta.get("blobFileSize")
            if isinstance(declared_bytes, int) and not isinstance(declared_bytes, bool) and declared_bytes != archive.stat().st_size:
                raise ValueError("archive size differs from provider metadata")
        r["downloaded_bytes"]=archive.stat().st_size
        r.update(inventory(archive))
        r["archive_acquired"]=True
    except Exception as exc:
        r["error"]=f"{type(exc).__name__}: {exc}"
    finally:
        receipt.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
        print(json.dumps(r,sort_keys=True))
    return 0 if r["archive_acquired"] else 1

if __name__=="__main__":
    raise SystemExit(main())
