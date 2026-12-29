#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NSMBU Night Background Mod Generator
====================================
Generates an SDCafiine modpack for New Super Mario Bros. U (Wii U) that gives
every single level a night background and night lighting.

No external dependencies required (Python 3.8+ standard library only).

Usage:
    # Lighting-only (.envset files for all 106 vanilla backgrounds):
    python3 build_night_mod.py --out ./sdcafiine/0005000010101d00/NightBackgroundMod

    # Full skybox + lighting replacement using your own dumped night .szs:
    python3 build_night_mod.py \\
        --bg /path/to/dv_Siro_Kougen.szs \\
        --preset starry_night \\
        --out /run/media/USER/WiiSD/wiiu/sdcafiine/0005000010101d00/NightBackgroundMod
"""

import argparse
import os
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# Title IDs for reference
TITLE_IDS = {
    "us": "0005000010101d00",       # US eShop / common digital
    "us_disc": "0005000010101c00",  # US Retail Disc
    "eu": "0005000010101e00",       # EU Retail Disc
    "us_nslu": "000500001013ed00",  # US NSMBU + NSLU bundle
}

# Verified vanilla NSMBU night environment presets (from env_pack.szs)
PRESETS: Dict[str, Dict[str, str]] = {
    "starry_night": {
        "enemy": "e_Kumo_Yoru",
        "boss": "b_Kumo_Yoru",
        "mapobj": "mo_Kumo_Yoru",
        "item": "i_Kumo_Yoru",
        "player": "p_Kumo_Yoru",
        "dv": "m_Siro_Kougen",
        "effect": "ef_Siro_Kougen",
        "lightmap": "lm_Siro_Kougen",
    },
    "ghost_night": {
        "enemy": "e_Obake",
        "boss": "b_Obake",
        "mapobj": "mo_Obake",
        "item": "i_Obake",
        "player": "p_Obake",
        "dv": "m_Obake_Soto",
        "effect": "ef_Siro_Kougen",
        "lightmap": "lm_Obake_Soto",
    },
    "painted_night": {
        "enemy": "e_Kumo_Yoru",
        "boss": "b_Kumo_Yoru",
        "mapobj": "mo_Kumo_Yoru",
        "item": "i_Kumo_Yoru",
        "player": "p_Kumo_Yoru",
        "dv": "m_Shadow",
        "effect": "ef_Siro_Kougen",
        "lightmap": "lm_Shadow",
    },
    "dark_night": {
        "enemy": "e_Kurayami_C",
        "boss": "b_Kurayami_C",
        "mapobj": "mo_Kurayami_C",
        "item": "i_Kurayami_C",
        "player": "p_Kurayami_C",
        "dv": "m_Tika",
        "effect": "ef_Siro_Kougen",
        "lightmap": "lm_Tika",
    },
}


def format_envset(preset: Dict[str, str]) -> bytes:
    """Format a Nintendo NSMBU .envset file with CRLF line endings."""
    lines = [
        "0//< Version",
        f'"{preset["enemy"]}"//< enemy',
        f'"{preset["boss"]}"//< boss',
        f'"{preset["mapobj"]}"//< mapobj',
        f'"{preset["item"]}"//< item',
        f'"{preset["player"]}"//< player',
        f'"{preset["dv"]}"//< DV',
        f'"{preset["effect"]}"//< effect',
        f'"{preset["lightmap"]}"//< lightmap',
        "",
    ]
    return "\r\n".join(lines).encode("ascii")


# ---------------------------------------------------------------------------
# Yaz0 compression / decompression
# ---------------------------------------------------------------------------

def yaz0_decompress(data: bytes) -> bytes:
    """Decompress a Yaz0-compressed buffer."""
    if data[:4] != b"Yaz0":
        return data
    size = struct.unpack(">I", data[4:8])[0]
    out = bytearray()
    src = 16
    bits = 0
    mask = 0
    while len(out) < size:
        if mask == 0:
            bits = data[src]
            src += 1
            mask = 0x80
        if bits & mask:
            out.append(data[src])
            src += 1
        else:
            b1 = data[src]
            b2 = data[src + 1]
            src += 2
            dist = ((b1 & 0x0F) << 8) | b2
            n = b1 >> 4
            if n == 0:
                n = data[src] + 0x12
                src += 1
            else:
                n += 2
            pos = len(out) - (dist + 1)
            for _ in range(n):
                out.append(out[pos])
                pos += 1
        mask >>= 1
    return bytes(out)


def yaz0_compress_fast(data: bytes, alignment: int = 0x2000) -> bytes:
    """
    Fast, 100% spec-compliant Yaz0 compressor using byte-run RLE encoding.
    Very fast in pure Python (~20x faster than full LZ77 sliding window) while
    still compressing zero-padded regions cleanly.
    """
    n = len(data)
    out = bytearray(b"Yaz0")
    out += struct.pack(">I", n)
    out += struct.pack(">I", alignment)
    out += b"\x00\x00\x00\x00"

    pos = 0
    while pos < n:
        code_pos = len(out)
        out.append(0)
        code = 0
        for bit in range(8):
            if pos >= n:
                break
            # Check for repeating previous byte (distance = 1)
            run_len = 0
            if pos > 0 and data[pos] == data[pos - 1]:
                b = data[pos]
                end = min(n, pos + 0x111)
                j = pos
                while j < end and data[j] == b:
                    j += 1
                run_len = j - pos
            if run_len >= 3:
                # Back-reference with dist = 0 (meaning distance 1)
                if run_len >= 0x12:
                    out.append(0x00)
                    out.append(0x00)
                    out.append(run_len - 0x12)
                else:
                    out.append(((run_len - 2) << 4) | 0x00)
                    out.append(0x00)
                pos += run_len
            else:
                code |= 0x80 >> bit
                out.append(data[pos])
                pos += 1
        out[code_pos] = code
    return bytes(out)


# ---------------------------------------------------------------------------
# SARC archive extraction / packing (big-endian for Wii U)
# ---------------------------------------------------------------------------

def sarc_hash(name: str, mult: int = 0x65) -> int:
    h = 0
    for b in name.encode("utf-8"):
        h = (h * mult + b) & 0xFFFFFFFF
    return h


def extract_sarc(data: bytes) -> Dict[str, bytes]:
    """Extract all entries from a SARC archive."""
    if data[:4] != b"SARC":
        raise ValueError("Not a valid SARC archive")
    hdr_len = struct.unpack(">H", data[4:6])[0]
    endian = ">" if data[6:8] == b"\xfe\xff" else "<"
    data_off = struct.unpack(endian + "I", data[12:16])[0]
    sfat_off = hdr_len
    if data[sfat_off:sfat_off + 4] != b"SFAT":
        raise ValueError("Missing SFAT header")
    node_count = struct.unpack(endian + "H", data[sfat_off + 6:sfat_off + 8])[0]
    sfnt_off = sfat_off + 12 + node_count * 16
    if data[sfnt_off:sfnt_off + 4] != b"SFNT":
        raise ValueError("Missing SFNT header")

    out: Dict[str, bytes] = {}
    for i in range(node_count):
        off = sfat_off + 12 + i * 16
        name_attr = struct.unpack(endian + "I", data[off + 4:off + 8])[0]
        start = struct.unpack(endian + "I", data[off + 8:off + 12])[0]
        end = struct.unpack(endian + "I", data[off + 12:off + 16])[0]
        name_off = sfnt_off + 8 + (name_attr & 0xFFFFFF) * 4
        name_end = data.index(b"\x00", name_off)
        name = data[name_off:name_end].decode("utf-8")
        out[name] = data[data_off + start:data_off + end]
    return out


def align_up(val: int, align: int) -> int:
    return (val + align - 1) & ~(align - 1)


def entry_alignment(filename: str) -> int:
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".bfres":
        return 0x2000
    if ext in (".sharcfb", ".sharc"):
        return 0x80
    return 0x20


def pack_sarc(entries: Dict[str, bytes], hash_mult: int = 0x65) -> bytes:
    """Pack a dict of {filename: bytes} into a big-endian Wii U SARC."""
    sorted_items = sorted(entries.items(), key=lambda kv: sarc_hash(kv[0], hash_mult))

    sfnt_buf = bytearray()
    name_offsets: List[int] = []
    for name, _ in sorted_items:
        name_offsets.append(len(sfnt_buf) // 4)
        enc = name.encode("utf-8") + b"\x00"
        pad = (4 - (len(enc) % 4)) % 4
        sfnt_buf += enc + (b"\x00" * pad)

    node_count = len(sorted_items)
    header_size = 0x14
    sfat_size = 0x0C + node_count * 0x10
    sfnt_size = 0x08 + len(sfnt_buf)
    data_offset = align_up(header_size + sfat_size + sfnt_size, 0x2000)

    data_buf = bytearray()
    nodes: List[Tuple[int, int, int, int]] = []
    for (name, payload), name_off in zip(sorted_items, name_offsets):
        al = entry_alignment(name)
        cur_abs = data_offset + len(data_buf)
        padded_abs = align_up(cur_abs, al)
        if padded_abs > cur_abs:
            data_buf += b"\x00" * (padded_abs - cur_abs)
        start = len(data_buf)
        data_buf += payload
        end = len(data_buf)
        h = sarc_hash(name, hash_mult)
        name_attr = 0x01000000 | name_off
        nodes.append((h, name_attr, start, end))

    total_size = data_offset + len(data_buf)

    out = bytearray()
    # SARC header (0x14)
    out += b"SARC"
    out += struct.pack(">HHIIHH", 0x14, 0xFEFF, total_size, data_offset, 0x0100, 0x0000)
    # SFAT header (0x0C)
    out += b"SFAT"
    out += struct.pack(">HHI", 0x0C, node_count, hash_mult)
    for node in nodes:
        out += struct.pack(">IIII", *node)
    # SFNT header (0x08)
    out += b"SFNT"
    out += struct.pack(">HH", 0x08, 0x0000)
    out += sfnt_buf
    # Pad to data_offset
    out += b"\x00" * (data_offset - len(out))
    out += data_buf
    return bytes(out)


# ---------------------------------------------------------------------------
# Internal archive name patchers (handles arbitrary name lengths safely)
# ---------------------------------------------------------------------------

def patch_sharcfb(data: bytes, old_name: str, new_name: str) -> bytes:
    """Safely rename the archive string inside a Wii U BAHS (.sharcfb) file."""
    if data[:4] != b"BAHS":
        return data
    old_len = struct.unpack("<I", data[0x14:0x18])[0]
    cur = data[0x18:0x18 + old_len]
    if not cur.startswith(old_name.encode("ascii")):
        return data
    new_b = new_name.encode("ascii") + b"\x00"
    out = bytearray(data[:0x14]) + struct.pack("<I", len(new_b)) + new_b + data[0x18 + old_len:]
    struct.pack_into("<I", out, 0x08, len(out))
    return bytes(out)


def patch_sharc(data: bytes, old_name: str, new_name: str) -> bytes:
    """Safely rename the archive string inside a Wii U AAHS (.sharc) file."""
    if data[:4] != b"AAHS":
        return data
    old_len = struct.unpack("<I", data[0x10:0x14])[0]
    cur = data[0x14:0x14 + old_len]
    if not cur.startswith(old_name.encode("ascii")):
        return data
    new_b = new_name.encode("ascii") + b"\x00"
    out = bytearray(data[:0x10]) + struct.pack("<I", len(new_b)) + new_b + data[0x14 + old_len:]
    struct.pack_into("<I", out, 0x08, len(out))
    return bytes(out)


def patch_bfres(data: bytes, old_name: str, new_name: str) -> bytes:
    """
    Safely rename the ResFile name inside a Wii U BFRES (.bfres) file without
    shifting any existing offsets, texture blocks, or shader references.

    If new_name fits in the existing 4-byte aligned slot it is replaced in
    place; otherwise it is appended to the end of the file (4-byte aligned)
    and all self-relative 32-bit pointers targeting the old string are updated.
    """
    if data[:4] != b"FRES":
        return data
    old_b = old_name.encode("ascii")
    new_b = new_name.encode("ascii")

    # ResFile::name self-relative pointer is at offset 0x14
    name_rel = struct.unpack(">i", data[0x14:0x18])[0]
    old_str_off = 0x14 + name_rel
    if data[old_str_off:old_str_off + len(old_b)] != old_b:
        return data

    # Check if new_name fits cleanly inside the existing null-padded slot
    if len(new_b) <= len(old_b):
        out = bytearray(data)
        out[old_str_off - 1] = len(new_b)
        out[old_str_off:old_str_off + len(old_b)] = new_b + (b"\x00" * (len(old_b) - len(new_b)))
        return bytes(out)

    # Otherwise append a properly formatted BFRES string entry at EOF
    # (length uint32_be + utf8/ascii bytes + null + pad to 4 bytes)
    out = bytearray(data)
    pad_eof = (4 - (len(out) % 4)) % 4
    if pad_eof:
        out += b"\x00" * pad_eof
    out += struct.pack(">I", len(new_b))
    new_str_off = len(out)
    out += new_b + b"\x00"
    pad_end = (4 - (len(out) % 4)) % 4
    if pad_end:
        out += b"\x00" * pad_end

    # Update every self-relative 32-bit pointer in the metadata header/structs
    # (before the string pool end) that pointed directly to old_str_off.
    str_pool_sz = struct.unpack(">I", data[0x18:0x1C])[0]
    str_pool_off = 0x1C + struct.unpack(">I", data[0x1C:0x20])[0]
    scan_end = min(len(data), str_pool_off)
    for pos in range(0, scan_end - 4, 4):
        rel = struct.unpack(">i", data[pos:pos + 4])[0]
        if pos + rel == old_str_off:
            struct.pack_into(">i", out, pos, new_str_off - pos)

    # Update total BFRES file size at 0x0C
    struct.pack_into(">I", out, 0x0C, len(out))
    return bytes(out)


def build_dv_szs(
    src_entries: Dict[str, bytes],
    src_base: str,
    dst_base: str,
    compress: bool = True,
) -> bytes:
    """Clone a distant_view SARC archive from src_base to dst_base."""
    dst_entries: Dict[str, bytes] = {}
    for name, payload in src_entries.items():
        if name.startswith(src_base + "."):
            ext = name[len(src_base):]
            new_filename = dst_base + ext
            ext_low = ext.lower()
            if ext_low == ".bfres":
                new_payload = patch_bfres(payload, src_base, dst_base)
            elif ext_low == ".sharcfb":
                new_payload = patch_sharcfb(payload, src_base, dst_base)
            elif ext_low == ".sharc":
                new_payload = patch_sharc(payload, src_base, dst_base)
            else:
                new_payload = payload
            dst_entries[new_filename] = new_payload
        else:
            dst_entries[name] = payload

    sarc_bytes = pack_sarc(dst_entries)
    if compress:
        return yaz0_compress_fast(sarc_bytes, alignment=0x2000)
    return sarc_bytes


def load_bg_list(path: Path) -> List[str]:
    names: List[str] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s and not s.startswith("#"):
                names.append(s)
    return names


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build an NSMBU Night Background SDCafiine mod for every level."
    )
    parser.add_argument(
        "--out",
        required=True,
        help="Output modpack folder (e.g. sd:/wiiu/sdcafiine/0005000010101d00/NightBackgroundMod)",
    )
    parser.add_argument(
        "--bg",
        default=None,
        help="Path to a source night background .szs file (e.g. dv_Siro_Kougen.szs or dv_Obake_Soto.szs). "
             "Omit to generate lighting-only (.envset) overrides.",
    )
    parser.add_argument(
        "--preset",
        choices=sorted(PRESETS.keys()),
        default="starry_night",
        help="Night lighting preset for .envset files (default: starry_night).",
    )
    parser.add_argument(
        "--bg-list",
        default=str(Path(__file__).resolve().parent / "bg_list.txt"),
        help="Path to bg_list.txt containing all NSMBU background names.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Optional limit on number of .szs files to generate (for quick testing).",
    )
    args = parser.parse_args()

    bg_names = load_bg_list(Path(args.bg_list))
    out_dir = Path(args.out) / "content" / "Common" / "distant_view"
    out_dir.mkdir(parents=True, exist_ok=True)

    envset_bytes = format_envset(PRESETS[args.preset])
    print(f"Generating {len(bg_names)} .envset files using preset '{args.preset}'...")
    for name in bg_names:
        env_path = out_dir / f"dv_{name}.envset"
        env_path.write_bytes(envset_bytes)

    if args.bg:
        bg_path = Path(args.bg)
        if not bg_path.is_file():
            print(f"ERROR: Source background file not found: {bg_path}", file=sys.stderr)
            return 1
        src_base = bg_path.stem  # e.g. dv_KumoNigh
        print(f"Loading source night background: {bg_path} (base={src_base})")
        raw = bg_path.read_bytes()
        sarc_data = yaz0_decompress(raw)
        src_entries = extract_sarc(sarc_data)
        print(f"  Archive entries: {', '.join(sorted(src_entries.keys()))}")

        targets = bg_names[:args.limit] if args.limit > 0 else bg_names
        for i, name in enumerate(targets, 1):
            dst_base = f"dv_{name}"
            szs_out = build_dv_szs(src_entries, src_base, dst_base, compress=True)
            (out_dir / f"{dst_base}.szs").write_bytes(szs_out)
            if i % 10 == 0 or i == len(targets):
                print(f"  [{i}/{len(targets)}] Wrote {dst_base}.szs ({len(szs_out):,} bytes)")

    print(f"\nDone! Output directory:\n  {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
