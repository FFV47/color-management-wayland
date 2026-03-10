"""ICC v2 display profile builder."""

import struct
from datetime import datetime

# D50 white point (PCS illuminant for ICC)
D50_X, D50_Y, D50_Z = 0.9642, 1.0000, 0.8249

# sRGB primaries (adapted to D50) — used as defaults
SRGB_RED_XYZ = (0.4360747, 0.2225045, 0.0139322)
SRGB_GREEN_XYZ = (0.3850649, 0.7168786, 0.0971045)
SRGB_BLUE_XYZ = (0.1430804, 0.0606169, 0.7141733)


# ── Low-level tag encoding ───────────────────────────────────────────────────

def _s15fixed16(value):
    return struct.pack(">i", int(round(value * 65536)))


def _pad4(buf):
    if len(buf) % 4 != 0:
        buf += b"\x00" * (4 - len(buf) % 4)
    return buf


def _make_xyz(x, y, z):
    return b"XYZ " + b"\x00" * 4 + _s15fixed16(x) + _s15fixed16(y) + _s15fixed16(z)


def _make_curve(values):
    buf = b"curv" + b"\x00" * 4 + struct.pack(">I", len(values))
    for v in values:
        buf += struct.pack(">H", max(0, min(65535, int(round(v * 65535)))))
    return _pad4(buf)


def _make_desc(text):
    ascii_bytes = text.encode("ascii", errors="replace") + b"\x00"
    buf = b"desc" + b"\x00" * 4
    buf += struct.pack(">I", len(ascii_bytes))
    buf += ascii_bytes
    buf += b"\x00" * 4   # Unicode language code
    buf += b"\x00" * 4   # Unicode count
    buf += b"\x00" * 2   # ScriptCode code
    buf += struct.pack(">B", 0)  # ScriptCode count
    buf += b"\x00" * 67  # ScriptCode string
    return _pad4(buf)


def _make_text(text):
    buf = b"text" + b"\x00" * 4 + text.encode("ascii", errors="replace") + b"\x00"
    return _pad4(buf)


def _make_chad(matrix_9):
    buf = b"sf32" + b"\x00" * 4
    for val in matrix_9:
        buf += _s15fixed16(val)
    return buf


def _make_vcgt(red_curve, green_curve, blue_curve):
    count = len(red_curve)
    buf = b"vcgt" + b"\x00" * 4
    buf += struct.pack(">I", 0)   # table type
    buf += struct.pack(">H", 3)   # channels
    buf += struct.pack(">H", count)
    buf += struct.pack(">H", 2)   # 16-bit entries
    for curve in [red_curve, green_curve, blue_curve]:
        for v in curve:
            buf += struct.pack(">H", max(0, min(65535, int(round(v * 65535)))))
    return _pad4(buf)


# ── Profile assembly ─────────────────────────────────────────────────────────

def build_icc_profile(
    red_trc, green_trc, blue_trc,
    red_xyz=None, green_xyz=None, blue_xyz=None,
    white_point=None, luminance=None, chad_matrix=None,
    description="Modified Display Profile",
    copyright_text="Created by icc_curve_tool",
    include_vcgt=False,
    vcgt_red=None, vcgt_green=None, vcgt_blue=None,
):
    """Build a complete ICC v2.1 display profile (mntr/RGB/XYZ)."""
    red_xyz = red_xyz or SRGB_RED_XYZ
    green_xyz = green_xyz or SRGB_GREEN_XYZ
    blue_xyz = blue_xyz or SRGB_BLUE_XYZ
    white_point = white_point or (D50_X, D50_Y, D50_Z)

    # Build tag payloads
    tag_data = {
        "desc": _make_desc(description),
        "cprt": _make_text(copyright_text),
        "wtpt": _make_xyz(*white_point),
        "rXYZ": _make_xyz(*red_xyz),
        "gXYZ": _make_xyz(*green_xyz),
        "bXYZ": _make_xyz(*blue_xyz),
        "rTRC": _make_curve(red_trc),
        "gTRC": _make_curve(green_trc),
        "bTRC": _make_curve(blue_trc),
    }

    if chad_matrix is not None:
        tag_data["chad"] = _make_chad(chad_matrix)
    if luminance is not None:
        tag_data["lumi"] = _make_xyz(*luminance)
    if include_vcgt:
        tag_data["vcgt"] = _make_vcgt(
            vcgt_red or red_trc, vcgt_green or green_trc, vcgt_blue or blue_trc,
        )

    # Determine tag order
    tag_order = ["desc", "cprt", "wtpt", "rXYZ", "gXYZ", "bXYZ", "rTRC", "gTRC", "bTRC"]
    if "chad" in tag_data:
        tag_order.insert(1, "chad")
    if "lumi" in tag_data:
        tag_order.insert(tag_order.index("wtpt") + 1, "lumi")
    if "vcgt" in tag_data:
        tag_order.append("vcgt")

    # Layout tags
    header_size = 128
    tag_table_size = 4 + len(tag_order) * 12
    data_start = header_size + tag_table_size
    if data_start % 4 != 0:
        data_start += 4 - (data_start % 4)

    current_offset = data_start
    tag_layout = []
    for sig in tag_order:
        td = tag_data[sig]
        tag_layout.append((sig, current_offset, len(td)))
        current_offset += len(td)
        if current_offset % 4 != 0:
            current_offset += 4 - (current_offset % 4)

    profile_size = current_offset

    # Header
    now = datetime.now()
    header = bytearray(128)
    struct.pack_into(">I", header, 0, profile_size)
    header[8:12] = bytes([2, 0x10, 0, 0])  # v2.1.0
    header[12:16] = b"mntr"
    header[16:20] = b"RGB "
    header[20:24] = b"XYZ "
    struct.pack_into(">HHHHHH", header, 24,
                     now.year, now.month, now.day,
                     now.hour, now.minute, now.second)
    header[36:40] = b"acsp"
    struct.pack_into(">i", header, 68, int(round(D50_X * 65536)))
    struct.pack_into(">i", header, 72, int(round(D50_Y * 65536)))
    struct.pack_into(">i", header, 76, int(round(D50_Z * 65536)))

    # Tag table
    tag_table = struct.pack(">I", len(tag_order))
    for sig, offset, size in tag_layout:
        tag_table += sig.encode("ascii")[:4]
        tag_table += struct.pack(">I", offset)
        tag_table += struct.pack(">I", size)

    # Assemble
    profile = bytearray(profile_size)
    profile[0:128] = header
    profile[128:128 + len(tag_table)] = tag_table
    for sig, offset, size in tag_layout:
        td = tag_data[sig]
        profile[offset:offset + len(td)] = td

    return bytes(profile)
