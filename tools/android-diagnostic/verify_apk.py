# SPDX-License-Identifier: GPL-3.0-only
"""Inspect final APK native libraries. No device-execution claim."""
import argparse
import json
import struct
import zipfile
from pathlib import Path

def elf_loads(data):
    if len(data)<64 or data[:6]!=b"\x7fELF\x02\x01" or struct.unpack_from("<H",data,18)[0]!=183:
        raise ValueError("not little-endian ELF64 AArch64")
    off=struct.unpack_from("<Q",data,32)[0]
    size,count=struct.unpack_from("<HH",data,54)
    if size<56 or count==0 or off+size*count>len(data):
        raise ValueError("invalid ELF program headers")
    loads=[]
    for i in range(count):
        kind,flags,p_off,vaddr,paddr,filesz,memsz,align=struct.unpack_from("<IIQQQQQQ",data,off+i*size)
        if kind==1:
            if align<16384 or align&(align-1) or p_off%16384!=vaddr%16384 or p_off+filesz>len(data) or filesz>memsz:
                raise ValueError("incompatible 16 KiB ELF load segment")
            loads.append(align)
    if not loads:
        raise ValueError("no load segments")
    return loads

def inspect(path):
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(set(names))!=len(names):
            raise ValueError("duplicate APK entries")
        libs=[n for n in names if n.startswith("lib/") and n.endswith(".so")]
        if not libs or any(not n.startswith("lib/arm64-v8a/") for n in libs):
            raise ValueError("wrong or missing native ABI")
        if "lib/arm64-v8a/libbr_extension.so" not in libs:
            raise ValueError("extension missing from exported APK")
        if not any(n.endswith("/libgodot_android.so") for n in libs):
            raise ValueError("Godot engine library missing")
        rows=[]
        for n in libs:
            info=z.getinfo(n)
            if info.file_size>512*1024*1024:
                raise ValueError("library exceeds budget")
            rows.append({"name":n,"load_alignments":elf_loads(z.read(info))})
        return {"scope":"android_apk_static_qualification","abi":"arm64-v8a",
                "libraries":rows,"elf_page_alignment_pass":True,
                "device_verified":False,"gameplay_verified":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("apk",type=Path)
    print(json.dumps(inspect(p.parse_args().apk),indent=2))
