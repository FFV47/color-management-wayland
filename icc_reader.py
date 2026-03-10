"""ICC profile binary reader."""

import struct


def read_icc_profile(path):
    """Read an ICC profile and extract colorimetric data and TRC curves."""
    with open(path, "rb") as f:
        data = f.read()

    profile = {}

    # Parse tag table
    tag_count = struct.unpack(">I", data[128:132])[0]
    tags = {}
    for i in range(tag_count):
        off = 132 + i * 12
        sig = data[off:off + 4].decode("ascii", errors="replace")
        t_offset = struct.unpack(">I", data[off + 4:off + 8])[0]
        t_size = struct.unpack(">I", data[off + 8:off + 12])[0]
        tags[sig] = (t_offset, t_size)

    def read_xyz_tag(sig):
        if sig not in tags:
            return None
        off, _ = tags[sig]
        x = struct.unpack(">i", data[off + 8:off + 12])[0] / 65536.0
        y = struct.unpack(">i", data[off + 12:off + 16])[0] / 65536.0
        z = struct.unpack(">i", data[off + 16:off + 20])[0] / 65536.0
        return (x, y, z)

    def read_trc_tag(sig):
        if sig not in tags:
            return None
        off, size = tags[sig]
        type_sig = data[off:off + 4]
        if type_sig == b"curv":
            count = struct.unpack(">I", data[off + 8:off + 12])[0]
            if count == 0:
                return [i / 255.0 for i in range(256)]
            if count == 1:
                gamma = struct.unpack(">H", data[off + 12:off + 14])[0] / 256.0
                return [pow(i / 255.0, gamma) for i in range(256)]
            values = []
            for j in range(count):
                val = struct.unpack(">H", data[off + 12 + j * 2:off + 14 + j * 2])[0]
                values.append(val / 65535.0)
            return values
        return None

    def read_chad():
        if "chad" not in tags:
            return None
        off, _ = tags["chad"]
        matrix = []
        for i in range(9):
            val = struct.unpack(">i", data[off + 8 + i * 4:off + 12 + i * 4])[0] / 65536.0
            matrix.append(val)
        return matrix

    profile["wtpt"] = read_xyz_tag("wtpt")
    profile["lumi"] = read_xyz_tag("lumi")
    profile["rXYZ"] = read_xyz_tag("rXYZ")
    profile["gXYZ"] = read_xyz_tag("gXYZ")
    profile["bXYZ"] = read_xyz_tag("bXYZ")
    profile["chad"] = read_chad()
    profile["rTRC"] = read_trc_tag("rTRC")
    profile["gTRC"] = read_trc_tag("gTRC")
    profile["bTRC"] = read_trc_tag("bTRC")
    profile["raw"] = data

    if "desc" in tags:
        off, size = tags["desc"]
        type_sig = data[off:off + 4]
        if type_sig == b"desc":
            str_len = struct.unpack(">I", data[off + 8:off + 12])[0]
            profile["description"] = data[off + 12:off + 12 + str_len - 1].decode("ascii", errors="replace")

    return profile
