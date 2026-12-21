# SPDX-License-Identifier: GPL-3.0-only
"""Per-stage Linux child resource accounting. Preserve exit status and logs."""

import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

out = Path(os.environ["OUT"])
stage = sys.argv[1]
log = out / (stage + ".log")
start = time.monotonic()
with log.open("wb") as stream:
    proc = subprocess.run(
        sys.argv[2:], check=False, stdout=stream, stderr=subprocess.STDOUT
    )
wall = time.monotonic() - start
r = resource.getrusage(resource.RUSAGE_CHILDREN)
stats = {
    "stage": stage,
    "exit": proc.returncode,
    "seconds": round(wall, 3),
    "cpu_s": round(r.ru_utime + r.ru_stime, 3),
    "cpu_percent": round((r.ru_utime + r.ru_stime) * 100 / wall, 1),
    "max_rss_kib": r.ru_maxrss,
}
with (out / "resources.jsonl").open("a") as f:
    print(json.dumps(stats), file=f)
print(stats)
if proc.returncode:
    print(log.read_text(errors="replace")[-2500:])
    sys.exit(1)
