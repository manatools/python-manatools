"""Image files for the YImage tests, written without an imaging library."""
import os
import struct
import tempfile
import zlib

RED = (200, 30, 30)
BLUE = (20, 20, 220)


def write_png(path, width, height, rgb=RED):
    """Write a solid-colour width x height RGB PNG to *path*."""
    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n"
                 + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(raw))
                 + chunk(b"IEND", b""))


class Fixtures:
    """A 40x20 red PNG, a 10x30 blue one, a file that is no image, a missing path."""

    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="mana-image-")
        self.wide = os.path.join(self.dir, "wide.png")
        write_png(self.wide, 40, 20, RED)
        self.tall = os.path.join(self.dir, "tall.png")
        write_png(self.tall, 10, 30, BLUE)
        self.corrupt = os.path.join(self.dir, "corrupt.png")
        with open(self.corrupt, "w") as fh:
            fh.write("not an image")
        self.missing = os.path.join(self.dir, "missing.png")


def is_test_colour(rgb, tolerance=12):
    return any(all(abs(a - b) <= tolerance for a, b in zip(rgb, ref)) for ref in (RED, BLUE))
