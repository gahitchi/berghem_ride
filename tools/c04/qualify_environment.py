# SPDX-License-Identifier: GPL-3.0-only
"""Launch the preserved Environment Realism Pass 01 qualification package."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / "output/environment-realism-01"
CANDIDATE = BATCH / "retained-branches"
ARCHIVE = ROOT.parent / "builds/castle-review-04-baseline"
ENGINE = ROOT.parent / "toolchain/Godot_v4.4.1-stable_linux.x86_64"
MANIFEST_SHA = "2f72533d32c9286c6b8a543ebce7374e9550a1453ec16d7c6e2ec88019d28327"
RUNTIME_SHA = "bdc96d21a67fd795ba454dd0acaaebe02abf64c0ffa32b35f8b1cddeb85d1a32"


def verify(path, expected):
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Saved qualification package hash differs for {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("ride", "viewer", "galleries"))
    parser.add_argument("--start", help="Jump directly to a named review start")
    parser.add_argument("--list-starts", action="store_true")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--smoke", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--headless", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        launch(args)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


def launch(args):
    if args.mode == "galleries":
        entry = Path(__file__).with_name("environment_qualification.html").resolve()
        if not entry.is_file():
            raise FileNotFoundError(entry)
        os.execvp("xdg-open", ["xdg-open", str(entry)])
    manifest_path = CANDIDATE / "manifest.json"
    verify(manifest_path, MANIFEST_SHA)
    starts = json.loads(manifest_path.read_bytes())["review_starts"]
    if args.list_starts:
        print("funicolare-bassa (default)")
        print("\n".join(sorted(starts)))
        return
    if args.start and args.start not in {"funicolare-bassa", *starts}:
        raise ValueError(f"Unknown review start {args.start!r}. Run with --list-starts.")
    project = ARCHIVE / "game"
    verify(project / "bin/libbr_extension.so", RUNTIME_SHA)
    command = [str(ENGINE), "--path", str(project), "--rendering-method", "forward_plus",
               "--rendering-driver", "vulkan", "--resolution", "1920x1080",
               "--script", str(Path(__file__).with_suffix(".gd"))]
    if args.headless:
        command.append("--headless")
    if args.fullscreen:
        command.append("--fullscreen")
    command += ["--", str(CANDIDATE), "--road-preview", "--powertrain-candidate",
                "--progressive-clutch", f"--c04-preview={MANIFEST_SHA}", "--lean-assist", "--keyboard-riding"]
    if args.start and args.start != "funicolare-bassa":
        command.append(f"--review-start={args.start}")
    env = {**os.environ, "BR_ENVIRONMENT_QUALIFICATION_MODE": args.mode,
           "BR_ENVIRONMENT_QUALIFICATION_SMOKE": str(int(args.smoke))}
    os.execve(ENGINE, command, env)


if __name__ == "__main__":
    main()
