#!/bin/bash
set -eu
export PATH=/usr/bin:/bin
export ALSOFT_DRIVERS=null PULSE_SERVER=unix:/tmp/br-no-pulse.sock
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=2
exec blender -b -noaudio "$1" --python-exit-code 31 -t 14 -P "$2" --python-expr 'import os,sys; sys.stdout.flush(); sys.stderr.flush(); os._exit(0)' -- "${@:3}"
