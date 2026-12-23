#!/usr/bin/env python3

"""Headless check of YImage on the ncurses backend.

No terminal needed: the widget draws into a fake window that records every
addstr(). Covered: the placeholder frame, the label shown inside it
(fallBackName, or the basename of the image), setImage() keeping an explicit
label, setZeroSize() asking for no room, setVisible(False), and the setters
rejecting invalid input.

Run directly: python3 tests/test_image_curses_headless.py (exit 0 = pass).
"""

import os
import sys

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))

from _image_fixtures import Fixtures, check_rejects  # noqa: E402
from manatools.aui.yui_common import YUIDimension  # noqa: E402
from manatools.aui.backends.curses.imagecurses import YImageCurses  # noqa: E402

FAILURES = []
H, V = YUIDimension.YD_HORIZ, YUIDimension.YD_VERT


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


class FakeWindow:
    """Records what the widget writes, so no real terminal is needed."""

    def __init__(self):
        self.writes = []

    def addstr(self, y, x, text, *args):
        self.writes.append((y, x, text))

    def text(self):
        return "".join(t for _, _, t in self.writes)


def draw(image, width=20, height=5):
    win = FakeWindow()
    image._draw(win, 0, 0, width, height)
    return win


def main():
    fx = Fixtures()

    # -- the placeholder frame -------------------------------------------------
    image = YImageCurses(None, fx.wide)
    image._create_backend_widget()
    win = draw(image)
    check("frame: drawn", bool(win.writes), win.writes)
    check("frame: box characters", any(c in win.text() for c in "╔╗╚╝═║+-|"), win.text())
    check("label: image basename", "wide.png" in win.text(), win.text())

    # -- fallBackName is the label --------------------------------------------
    image = YImageCurses(None, fx.wide, "My logo")
    image._create_backend_widget()
    check("label: fallBackName wins over the basename",
          "My logo" in draw(image).text() and "wide.png" not in draw(image).text(),
          draw(image).text())
    image.setImage(fx.tall)
    check("label: an explicit fallBackName survives setImage",
          "My logo" in draw(image).text(), draw(image).text())
    check("imageFileName follows setImage", image.imageFileName() == fx.tall)

    image = YImageCurses(None, fx.wide)
    image._create_backend_widget()
    image.setImage(fx.tall)
    check("label: a derived one follows setImage",
          "tall.png" in draw(image).text(), draw(image).text())
    image.setImage("")
    check("label: empty name clears it", draw(image).text().strip("╔╗╚╝═║ ") == "",
          draw(image).text())

    # -- zero size and visibility ---------------------------------------------
    image = YImageCurses(None, fx.wide)
    image._create_backend_widget()
    image.setZeroSize(H, True)
    check("zero size: nothing drawn", draw(image).writes == [], draw(image).writes)
    check("zero size: getters", image.hasZeroSize(H) and not image.hasZeroSize(V))
    image.setZeroSize(H, False)
    check("zero size off: drawn again", bool(draw(image).writes))
    image.setVisible(False)
    check("hidden: nothing drawn", draw(image).writes == [], draw(image).writes)
    image.setVisible(True)

    # -- no room to draw -------------------------------------------------------
    check("zero width allocation: nothing drawn", draw(image, width=0).writes == [])
    check("zero height allocation: nothing drawn", draw(image, height=0).writes == [])

    # -- stored but unused flags ----------------------------------------------
    image.setAutoScale(True)
    check("autoScale stored", image.autoScale() is True)
    image.setAutoScale(False)

    # -- invalid input is rejected, not stored ---------------------------------
    image = YImageCurses(None, fx.wide)
    image._create_backend_widget()
    check_rejects(check, image, fx)

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED: {FAILURES}")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
