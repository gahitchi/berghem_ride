# SPDX-License-Identifier: GPL-3.0-only
"""Inspect source ZIPs and extract exactly one explicitly selected regular file.
Never extract an entire untrusted archive. No network or geometry admission.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import tempfile
import zipfile

def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def validate_member(info):
    p = PurePosixPath(info.filename)
    mode = stat.S_IFMT(info.external_attr >> 16)
    if (p.is_absolute() or ".." in p.parts or "\\" in info.filename or
            ":" in info.filename or info.is_dir() or mode not in (0, stat.S_IFREG)):
        raise ValueError("not a safe regular archive member")
    if info.flag_bits & 1:
        raise ValueError("encrypted archive member")

def inventory(archive):
    with zipfile.ZipFile(archive) as z:
        return {"archive_sha256": digest(archive),
                "members": [{"name": i.filename, "bytes": i.file_size,
                             "compressed_bytes": i.compress_size}
                            for i in z.infolist()],
                "geometry_validated": False}

def extract(archive, member, output, max_bytes=512*1024*1024):
    output = Path(output)
    if max_bytes <= 0 or output.exists() or output.is_symlink():
        raise ValueError("invalid budget or output already exists")
    with zipfile.ZipFile(archive) as z:
        matches = [i for i in z.infolist() if i.filename == member]
        if len(matches) != 1:
            raise ValueError("member must exist uniquely")
        info = matches[0]
        validate_member(info)
        if info.file_size > max_bytes:
            raise ValueError("archive member exceeds extraction budget")
        output.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        h = hashlib.sha256()
        try:
            with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as f:
                tmp = Path(f.name)
                total = 0
                with z.open(info) as src:
                    while True:
                        block = src.read(1024*1024)
                        if not block:
                            break
                        total += len(block)
                        if total > max_bytes or total > info.file_size:
                            raise ValueError("actual bytes exceed budget")
                        h.update(block)
                        f.write(block)
                if total != info.file_size:
                    raise ValueError("incomplete archive member")
            # Atomic publication without replacing an existing destination.
            os.link(tmp, output)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
    return {"archive_sha256": digest(archive), "member": member, "bytes": total,
            "sha256": h.hexdigest(), "geometry_validated": False}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("--member")
    p.add_argument("--output", type=Path)
    p.add_argument("--max-bytes", type=int, default=512*1024*1024)
    a = p.parse_args()
    if (a.member is None) != (a.output is None):
        p.error("--member and --output must be supplied together")
    try:
        r = inventory(a.archive) if a.member is None else extract(a.archive, a.member, a.output, a.max_bytes)
        print(json.dumps(r, sort_keys=True))
    except (ValueError, OSError, zipfile.BadZipFile, RuntimeError) as e:
        p.exit(1, f"archive rejected: {e}\n")
if __name__ == "__main__":
    main()
