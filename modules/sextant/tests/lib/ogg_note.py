"""ogg_note.py FILE PACKETS: a mono Ogg Opus file of that many 20 ms packets of silence, the container and codec of a
Telegram voice note. Written by hand, since no tool of a plain macOS writes one and this repo holds no recordings."""
import struct
import sys


def crc(data: bytes) -> int:
    reg = 0
    for byte in data:
        reg ^= byte << 24
        for _ in range(8):
            reg = (reg << 1 ^ (0x04C11DB7 if reg & 0x80000000 else 0)) & 0xFFFFFFFF
    return reg


def page(kind: int, granule: int, seq: int, packet: bytes) -> bytes:
    head = struct.pack("<4sBBqIII", b"OggS", 0, kind, granule, 1, seq, 0) + bytes([1, len(packet)])
    whole = head + packet
    return whole[:22] + struct.pack("<I", crc(whole)) + whole[26:]


name, n = sys.argv[1], int(sys.argv[2])
out = page(2, 0, 0, struct.pack("<8sBBHIhB", b"OpusHead", 1, 1, 312, 48000, 0, 0))
out += page(0, 0, 1, struct.pack("<8sI4sI", b"OpusTags", 4, b"made", 0))
for i in range(n):
    out += page(4 if i == n - 1 else 0, 960 * (i + 1), i + 2, b"\xf8\xff\xfe")
with open(name, "wb") as f:
    f.write(out)
