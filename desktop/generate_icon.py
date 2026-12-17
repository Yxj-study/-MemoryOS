from __future__ import annotations

import struct
from pathlib import Path


def generate_shiyi_ico(out_path: Path) -> Path:
    """
    Generate a clean 64x64 32-bit RGBA Windows .ico file for MemoryOS (拾忆)
    with warm cyan-teal (#2C6D6A) rounded emblem and warm ivory inner ring,
    requiring zero external image libraries.
    """
    size = 64
    pixels = bytearray()
    cx = cy = (size - 1) / 2.0

    # ICO BMP data is stored bottom-up (BGRA)
    for y in range(size - 1, -1, -1):
        for x in range(size):
            dx = abs(x - cx)
            dy = abs(y - cy)
            # Rounded square signed distance
            r_corner = 14.0
            half = 29.0
            qx = max(dx - (half - r_corner), 0.0)
            qy = max(dy - (half - r_corner), 0.0)
            dist = (qx * qx + qy * qy) ** 0.5 - r_corner

            if dist > 0.5:
                pixels.extend((0, 0, 0, 0))  # transparent outside
                continue

            # Subtle inner time-ring and central spark
            rad = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
            if 15.0 <= rad <= 18.2:
                # Warm ivory ring (#FAF8F5)
                pixels.extend((0xF5, 0xF8, 0xFA, 255))
            elif rad <= 6.0:
                # Warm amber core (#D49D6A)
                pixels.extend((0x6A, 0x9D, 0xD4, 255))
            else:
                # Calm cyan-teal surface (#2C6D6A)
                pixels.extend((0x6A, 0x6D, 0x2C, 255))

    # 1-bit AND mask (all 0 since alpha channel controls transparency)
    and_mask = b"\x00" * ((size // 8) * size)

    # BITMAPINFOHEADER (height = 2 * size for ICO XOR+AND)
    bih = struct.pack(
        "<IIIHHIIIIII",
        40,
        size,
        size * 2,
        1,
        32,
        0,
        len(pixels) + len(and_mask),
        0,
        0,
        0,
        0,
    )
    img_data = bih + bytes(pixels) + and_mask

    # ICONDIR + ICONDIRENTRY
    icondir = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack(
        "<BBBBHHII",
        size,
        size,
        0,
        0,
        1,
        32,
        len(img_data),
        6 + 16,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(icondir + entry + img_data)
    return out_path


if __name__ == "__main__":
    p = generate_shiyi_ico(Path(__file__).parent / "shiyi.ico")
    print(f"Generated icon: {p}")
