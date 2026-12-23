#!/usr/bin/env python3

"""Headless check of YImage on the Qt backend (QT_QPA_PLATFORM=offscreen).

Puts the image in a 300x100 area and looks at what is painted:
- natural size by default; a stretchable axis fills the area and deforms;
  setAutoScale() fits the area, aspect ratio preserved, scaling up too;
- setZeroSize() drops the preferred size in that dimension;
- setImage() swaps the image; a missing file, an unknown icon name, a file
  that is no image and the empty name all clear the widget.

Theme icons are not checked: the offscreen platform has no icon theme.

Exit code 0 = pass.
"""

import os
import sys

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtWidgets, QtCore, QtGui  # noqa: E402

from _image_fixtures import Fixtures, check_rejects, is_test_colour  # noqa: E402
from manatools.aui.yui_common import YUIDimension  # noqa: E402
from manatools.aui.backends.qt.imageqt import YImageQt  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
FAILURES = []
KEEP = []
H, V = YUIDimension.YD_HORIZ, YUIDimension.YD_VERT


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def settle():
    for _ in range(3):
        app.processEvents()


def painted(widget):
    """Size of the area covered by the test image, or None."""
    img = widget.grab().toImage()
    xs, ys = [], []
    for y in range(img.height()):
        for x in range(img.width()):
            if is_test_colour(QtGui.QColor(img.pixel(x, y)).getRgb()[:3]):
                xs.append(x)
                ys.append(y)
    return (max(xs) - min(xs) + 1, max(ys) - min(ys) + 1) if xs else None


def host(image, size=(300, 100)):
    top = QtWidgets.QWidget()
    lay = QtWidgets.QVBoxLayout(top)
    lay.setContentsMargins(0, 0, 0, 0)
    image._create_backend_widget()
    w = image.get_backend_widget()
    lay.addWidget(w, 0, QtCore.Qt.AlignmentFlag(0))
    top.resize(*size)
    top.show()
    settle()
    KEEP.append(top)
    return w


def make(fx, name=None, stretch=(), auto=False, zero=(), size=(300, 100)):
    image = YImageQt(None, fx.wide if name is None else name)
    for dim in stretch:
        image.setStretchable(dim, True)
    if auto:
        image.setAutoScale(True)
    for dim in zero:
        image.setZeroSize(dim, True)
    return image, host(image, size)


def main():
    fx = Fixtures()

    _, w = make(fx)
    check("default: natural size", painted(w) == (40, 20) and (w.width(), w.height()) == (40, 20),
          (painted(w), w.size()))
    _, w = make(fx, stretch=(H, V))
    check("stretch both: fills and deforms", painted(w) == (300, 100), painted(w))
    _, w = make(fx, stretch=(H,))
    check("stretch horiz: width only", painted(w) == (300, 20), painted(w))
    _, w = make(fx, stretch=(V,))
    check("stretch vert: height only", painted(w) == (40, 100), painted(w))
    _, w = make(fx, auto=True)
    check("autoscale: scales up, aspect kept", painted(w) == (200, 100), painted(w))
    _, w = make(fx, auto=True, size=(20, 100))
    check("autoscale: scales down, aspect kept", painted(w) == (20, 10), painted(w))
    image, w = make(fx, auto=True)
    check("autoscale: no minimum size", w.minimumSizeHint() == QtCore.QSize(0, 0), w.minimumSizeHint())
    image.setAutoScale(False)
    settle()
    check("autoscale off: natural size again", painted(w) == (40, 20), painted(w))

    image, w = make(fx, zero=(H, V))
    check("zero size: no preferred size", w.sizeHint() == QtCore.QSize(0, 0)
          and w.minimumSizeHint() == QtCore.QSize(0, 0), (w.sizeHint(), w.minimumSizeHint()))
    check("zero size: getters", image.hasZeroSize(H) and image.hasZeroSize(V))
    image, w = make(fx, zero=(H,))
    check("zero width only", w.sizeHint() == QtCore.QSize(0, 20), w.sizeHint())
    image.setZeroSize(H, False)
    settle()
    check("zero size off: preferred size back", w.sizeHint() == QtCore.QSize(40, 20), w.sizeHint())
    image, w = make(fx, stretch=(H, V), zero=(H, V))
    check("zero size + stretch: fills the area", painted(w) == (300, 100), painted(w))

    image, w = make(fx)
    image.setImage(fx.tall)
    settle()
    check("setImage: other file", painted(w) == (10, 30) and image.imageFileName() == fx.tall, painted(w))
    for label, name in (("missing file", fx.missing), ("empty name", ""),
                        ("unknown icon name", "mana-no-such-icon"), ("corrupt file", fx.corrupt)):
        image.setImage(fx.tall)
        settle()
        image.setImage(name)
        settle()
        pm = w.pixmap()
        check(f"setImage: {label} clears", painted(w) is None and (pm is None or pm.isNull())
              and image.imageFileName() == name, (painted(w), image.imageFileName()))
    image.setImage(fx.wide)
    settle()
    check("setImage: shows again after a failure", painted(w) == (40, 20), painted(w))

    for label, name in (("missing file", fx.missing), ("corrupt file", fx.corrupt), ("empty name", "")):
        _, w = make(fx, name=name)
        check(f"construction: {label} shows nothing", painted(w) is None)

    # Theme icons cannot be looked up offscreen, so the resolver is stubbed:
    # a bare name yields a QIcon shipping several raster sizes.  The contract
    # is that a theme icon still shows at THEME_ICON_SIZE_PX, not at its
    # largest available size (GTK looks it up at 48, the web CSS sizes it).
    import manatools.aui.backends.qt.imageqt as imageqt
    big = QtGui.QPixmap(128, 128)
    big.fill(QtGui.QColor(200, 30, 30))
    small = QtGui.QPixmap(16, 16)
    small.fill(QtGui.QColor(200, 30, 30))
    multi = QtGui.QIcon()
    multi.addPixmap(small)
    multi.addPixmap(big)
    real_resolve = imageqt._qt_resolve_icon
    imageqt._qt_resolve_icon = lambda name: multi if name == "stub-theme-icon" else real_resolve(name)
    try:
        image, w = make(fx, name="stub-theme-icon")
        check("theme icon: sizes available", len(multi.availableSizes()) >= 2, multi.availableSizes())
        check("theme icon: natural size is 48 px, not the largest",
              painted(w) == (48, 48), painted(w))
    finally:
        imageqt._qt_resolve_icon = real_resolve

    # the isodumper pattern: auto-scaled image inside an alignment container
    # keeps its natural size and height-for-width, instead of expanding
    image, w = make(fx, auto=True)
    check("autoscale: height-for-width", w.hasHeightForWidth() and w.heightForWidth(20) == 10,
          (w.hasHeightForWidth(), w.heightForWidth(20)))
    check("autoscale: hfw capped at natural height", w.heightForWidth(4000) == 20, w.heightForWidth(4000))
    check("autoscale: preferred hint is the natural size", w.sizeHint() == QtCore.QSize(40, 20), w.sizeHint())
    check("autoscale: policy is Preferred, not Expanding",
          w.sizePolicy().horizontalPolicy() == QtWidgets.QSizePolicy.Policy.Preferred
          and w.sizePolicy().verticalPolicy() == QtWidgets.QSizePolicy.Policy.Preferred,
          w.sizePolicy())

    late = YImageQt(None, fx.wide)
    late.setImage(fx.tall)
    check("setImage before the widget exists", late.imageFileName() == fx.tall)
    w = host(late)
    check("... is shown once created", painted(w) == (10, 30), painted(w))

    # -- invalid input is rejected, not stored ---------------------------------
    image, _ = make(fx)
    check_rejects(check, image, fx)

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED: {FAILURES}")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
