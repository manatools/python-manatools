"""Image files for the YImage tests, written without an imaging library."""
import os
import struct
import tempfile
import zlib

from manatools.aui.yui_common import YUIDimension

H, V = YUIDimension.YD_HORIZ, YUIDimension.YD_VERT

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


def check_rejects(check, image, fx):
    """Check that every YImage setter rejects invalid input and changes nothing.

    Shared by the per-backend tests: the API contract is the same everywhere.
    *image* must be a YImage showing fx.wide, with no zero size, no stretch
    and auto-scale off.  *check* is the caller's check(name, cond, detail).
    """
    calls = (
        ("setImage(None)", lambda: image.setImage(None), TypeError),
        ("setImage(42)", lambda: image.setImage(42), TypeError),
        ("setImage(True)", lambda: image.setImage(True), TypeError),
        ("setImage(b'x')", lambda: image.setImage(b"/tmp/x.png"), TypeError),
        ("setAutoScale('yes')", lambda: image.setAutoScale("yes"), TypeError),
        ("setAutoScale(1)", lambda: image.setAutoScale(1), TypeError),
        ("setAutoScale(None)", lambda: image.setAutoScale(None), TypeError),
        ("setZeroSize(str, True)", lambda: image.setZeroSize("horiz", True), TypeError),
        ("setZeroSize(0, True)", lambda: image.setZeroSize(0, True), TypeError),
        ("setZeroSize(H, 'no')", lambda: image.setZeroSize(H, "no"), TypeError),
        ("setZeroSize(H, 1)", lambda: image.setZeroSize(H, 1), TypeError),
        ("hasZeroSize(str)", lambda: image.hasZeroSize("horiz"), TypeError),
        ("setStretchable(str, True)", lambda: image.setStretchable("horiz", True), TypeError),
        ("setStretchable(H, 1)", lambda: image.setStretchable(H, 1), TypeError),
        ("setStretchable(H, None)", lambda: image.setStretchable(H, None), TypeError),
    )
    for label, call, want in calls:
        try:
            call()
            check(f"rejects {label}", False, "no exception raised")
        except want:
            check(f"rejects {label}", True)
        except Exception as exc:  # noqa: BLE001 - the wrong exception is a failure
            check(f"rejects {label}", False, f"{type(exc).__name__}: {exc}")

    # A rejected call leaves the widget exactly as it was.
    check("rejected calls change nothing",
          image.imageFileName() == fx.wide and image.autoScale() is False
          and image.hasZeroSize(H) is False and image.hasZeroSize(V) is False
          and bool(image.stretchable(H)) is False and bool(image.stretchable(V)) is False,
          (image.imageFileName(), image.autoScale(),
           image.hasZeroSize(H), image.hasZeroSize(V)))

    # The empty name is valid: it clears the image.
    try:
        image.setImage("")
        check("accepts the empty name", image.imageFileName() == "")
    except Exception as exc:  # noqa: BLE001
        check("accepts the empty name", False, f"{type(exc).__name__}: {exc}")
    image.setImage(fx.wide)
