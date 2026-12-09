# SPDX-License-Identifier: GPL-3.0-only
"""Validate a local source manifest and verify the bytes before admission.
Metadata completeness is not proof of licensing or surveyed accuracy.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse

REQUIRED = ("id", "url", "provider", "version", "survey_date", "retrieved_date",
            "sha256", "crs", "vertical_datum", "license", "attribution",
            "accuracy_statement", "release_rights")
def verify(manifest, source):
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    for key in REQUIRED:
        if not isinstance(manifest.get(key), str) or not manifest[key].strip():
            raise ValueError(f"missing {key}")
    for key in ("crs", "vertical_datum", "license", "release_rights"):
        if manifest[key].strip().lower() in {"unknown", "pending", "unverified", "n/a"}:
            raise ValueError(f"unresolved {key}")
    url = urlparse(manifest["url"])
    if url.scheme != "https" or not url.netloc:
        raise ValueError("source URL must be HTTPS")
    if manifest["release_rights"] not in {"redistributable", "local_only"}:
        raise ValueError("release rights require explicit classification")
    if not re.fullmatch(r"[a-f0-9]{64}", manifest["sha256"]):
        raise ValueError("invalid SHA-256")
    with Path(source).open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    if h.hexdigest() != manifest["sha256"]:
        raise ValueError("source checksum mismatch")
    return {"id": manifest["id"], "checksum_verified": True,
            "release_rights": manifest["release_rights"],
            "geometry_validated": False, "license_independently_reviewed": False}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(json.loads(args.manifest.read_text()), args.source), sort_keys=True))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"source rejected: {exc}\n")

if __name__ == "__main__":
    main()
