#!/usr/bin/env python3

"""Headless check of YChartSegmentBar on the Qt backend (QT_QPA_PLATFORM=offscreen).

Paints sample bars (custom colors, used fractions, minimum widths, legend,
empty bar), optionally saving them to a PNG for a visual check; checks
pixel colors of the free tint and the frame; then drives the widget with
synthetic mouse/key events: clicks on segments, Left/Right + Enter/Space,
notify(False), disabled state, literal tooltips.

No display needed.  Run directly:
    python3 tests/test_chartsegmentbar_qt_headless.py [out.png]
(exit 0 = pass).
"""

import os
import sys

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtWidgets, QtCore, QtGui  # noqa: E402

from manatools.aui.yui_common import YChartLegendPosition, YEventReason  # noqa: E402
from manatools.aui.backends.qt.chartsegmentbarqt import YChartSegmentBarQt  # noqa: E402

W, H = 480, 120
FAILURES = []
POSTED = []
SEGMENTS = [
    ("sda1\next4 1.8 TiB", 1.8, "#3b6ea5", 0.69, "Mounted on /mnt/d1"),
    ("swap", 0.4, "#b58900", 1.0),
    ("free", 2.0, None, None),
]


class QTest:
    """Minimal stand-in: PySide6 builds do not always ship QtTest."""
    @staticmethod
    def mouseClick(w, pos):
        pf = QtCore.QPointF(pos)
        b = QtCore.Qt.MouseButton.LeftButton
        for t in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
            ev = QtGui.QMouseEvent(t, pf, w.mapToGlobal(pf), b, b, QtCore.Qt.KeyboardModifier.NoModifier)
            QtWidgets.QApplication.sendEvent(w, ev)

    @staticmethod
    def keyClick(w, key):
        QtWidgets.QApplication.sendEvent(w, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, key,
                                                            QtCore.Qt.KeyboardModifier.NoModifier))


class _Dialog:
    def _post_event(self, ev):
        POSTED.append(ev)


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def make(label="Disk", segments=SEGMENTS, legend=YChartLegendPosition.Hidden,
         min_width=24, selected=-1):
    b = YChartSegmentBarQt(None, label)
    b.findDialog = lambda: _Dialog()
    b.setSegments(segments)
    b.setLegendPosition(legend)
    b.setMinimumSegmentWidth(min_width)
    if selected >= 0:
        b.setSelectedSegment(selected)
    b._create_backend_widget()
    w = b.get_backend_widget()
    w.resize(W, H)
    w.show()
    app.processEvents()
    w.grab()        # paint once so the bar layout is known
    return b, w


def segment_center(b, w, i):
    left, width = w._bar
    n = b.segmentCount()
    total = max(1.0, width - (n - 1) * 2)
    x0, x1 = b._segment_layout(total)[i]
    return QtCore.QPointF(left + (x0 + x1) / 2.0 + i * 2, H / 2.0)


def pixel(img, pt):
    return img.pixelColor(pt.toPoint())


def near(c, hex_color, tol=40):
    q = QtGui.QColor(hex_color)
    return abs(c.red() - q.red()) + abs(c.green() - q.green()) + abs(c.blue() - q.blue()) <= tol


def main():
    cases = [
        dict(),
        dict(legend=YChartLegendPosition.Bottom, selected=0),
        dict(min_width=120),
        dict(segments=[("only", 1, None, 0.5)], label=""),
        dict(segments=[]),
    ]
    bars = [make(**kw) for kw in cases]      # keep owners alive: the canvas holds a weakref
    shots = [w.grab().toImage() for _b, w in bars]
    img = QtGui.QImage(W, H * len(shots), QtGui.QImage.Format.Format_ARGB32)
    img.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(img)
    for i, s in enumerate(shots):
        p.drawImage(0, H * i, s)
        p.setPen(QtGui.QColor("#888"))
        p.drawLine(0, H * i, W, H * i)
    p.end()
    if len(sys.argv) > 1:
        img.save(sys.argv[1])
    check("paint: all samples", all(not s.isNull() for s in shots))

    # -- pixels --------------------------------------------------------------
    b, w = bars[0]
    shot = w.grab().toImage()
    check("layout: bar known", w._bar is not None and w._bar[1] > 100, w._bar)
    # free segment (no used area): its middle is the light tint of its color
    c_free = pixel(shot, segment_center(b, w, 2))
    check("pixel: free tint", near(c_free, b._free_fill(2)), c_free.name())
    # fully used segment: its middle is darker than the free tint
    c_used = pixel(shot, segment_center(b, w, 1))
    check("pixel: used darker than free",
          c_used.lightness() < QtGui.QColor(b._free_fill(1)).lightness(), c_used.name())
    # frame: pixel at the segment's top edge is the segment color
    left, width = w._bar
    x0, x1 = b._segment_layout(max(1.0, width - 4))[0]
    frame_pt = QtCore.QPointF(left + (x0 + x1) / 2.0, w._layout(b)[1].top() + 1)
    check("pixel: frame color", near(pixel(shot, frame_pt), "#3b6ea5"),
          pixel(shot, frame_pt).name())

    # minimum width respected on the painted layout
    b2, w2 = bars[2]
    total = w2._bar[1] - 4
    widths = [x1 - x0 for x0, x1 in b2._segment_layout(total)]
    check("layout: minimum width", all(ww >= min(120, total / 3) - 1e-6 for ww in widths), widths)

    # -- clicks ----------------------------------------------------------------
    POSTED.clear()
    QTest.mouseClick(w, segment_center(b, w, 1).toPoint())
    check("click: segment posts Activated", len(POSTED) == 1 and POSTED[0].widget() is b
          and POSTED[0].reason() == YEventReason.Activated and b.selectedSegment() == 1)
    QTest.mouseClick(w, QtCore.QPoint(1, 1))
    check("click: outside bar ignored", len(POSTED) == 1)

    w.setFocus()
    QTest.keyClick(w, QtCore.Qt.Key.Key_Right)
    check("keys: Right moves selection", b.selectedSegment() == 2 and len(POSTED) == 1)
    QTest.keyClick(w, QtCore.Qt.Key.Key_Right)
    check("keys: Right stops at the end", b.selectedSegment() == 2)
    QTest.keyClick(w, QtCore.Qt.Key.Key_Left)
    check("keys: Left moves selection", b.selectedSegment() == 1)
    QTest.keyClick(w, QtCore.Qt.Key.Key_Return)
    QTest.keyClick(w, QtCore.Qt.Key.Key_Space)
    check("keys: Enter/Space activate", len(POSTED) == 3)
    QTest.keyClick(w, QtCore.Qt.Key.Key_A)
    check("keys: others ignored", len(POSTED) == 3)

    b.setNotify(False)
    QTest.mouseClick(w, segment_center(b, w, 0).toPoint())
    check("notify off: selects, no event", b.selectedSegment() == 0 and len(POSTED) == 3)
    b.setNotify(True)
    b.setEnabled(False)
    app.processEvents()
    QTest.mouseClick(w, segment_center(b, w, 1).toPoint())
    check("disabled: no event", len(POSTED) == 3 and not w.isEnabled())
    b.setEnabled(True)

    # -- tooltip ------------------------------------------------------------------
    shown = []
    orig = QtWidgets.QToolTip.showText
    QtWidgets.QToolTip.showText = lambda pos, text, *a: shown.append(text)
    try:
        pos = segment_center(b, w, 0).toPoint()
        ev = QtGui.QHelpEvent(QtCore.QEvent.Type.ToolTip, pos, w.mapToGlobal(pos))
        w.event(ev)
    finally:
        QtWidgets.QToolTip.showText = orig
    check("tooltip: literal label + used", shown and "sda1" in shown[0]
          and "used 69%" in shown[0] and "Mounted on /mnt/d1" in shown[0], shown)

    # -- live update ---------------------------------------------------------------
    b.setSegmentColor(2, "#cc0000")
    shot = w.grab().toImage()
    check("update: color change repaints", near(pixel(shot, segment_center(b, w, 2)),
                                                b._free_fill(2)))
    check("size hints", w.sizeHint().width() > 0 and w.minimumSizeHint().height() > 0)

    print("FAILED: " + ", ".join(FAILURES) if FAILURES else "all passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
