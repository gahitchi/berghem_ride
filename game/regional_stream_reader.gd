# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Thread worker has no scene access and receives only immutable arguments.
func read_payload(path: String,size: int) -> PackedByteArray:
    var f:=FileAccess.open(path,FileAccess.READ)
    if f==null or f.get_length()!=size:
        return PackedByteArray()
    var data:=f.get_buffer(size)
    f.close()
    return data if data.size()==size else PackedByteArray()
