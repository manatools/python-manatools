#!/usr/bin/env python3

"""Automated check of YChartSegmentBar on the GTK backend.

Needs a GDK display but no interaction; a headless one works:

    gtk4-broadwayd :5 &
    GDK_BACKEND=broadway BROADWAY_DISPLAY=:5 python3 tests/test_chartsegmentbar_gtk_headless.py [out.png]

Paints sample bars (custom colors, used fractions, minimum widths, legend,
empty bar) into a cairo image surface, optionally saved to PNG for a visual
check; probes pixel colors of the free tint, used area and frame; shows one
bar in a real Gtk.Window to make sure GTK draws it; and drives the input
handlers: clicks, Left/Right + Enter/Space, notify(False), query-tooltip.

Exit code 0 = pass.
"""

import os
import sys
import time

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Gdk  # noqa: E402
import cairo  # noqa: E402

from manatools.aui.yui_common import YChartLegendPosition, YEventReason  # noqa: E402
from manatools.aui.backends.gtk.chartsegmentbargtk import YChartSegmentBarGtk  # noqa: E402

W, H = 480, 120
FAILURES = []
POSTED = []
WINDOWS = []
SEGMENTS = [
    ("sda1\next4 1.8 TiB", 1.8, "#3b6ea5", 0.69, "Mounted on /mnt/d1"),
    ("swap", 0.4, "#b58900", 1.0),
    ("free", 2.0, None, None),
]


class _Dialog:
    def _post_event(self, ev):
        POSTED.append(ev)


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def make(label="Disk", segments=SEGMENTS, legend=YChartLegendPosition.Hidden,
         min_width=24, selected=-1):
    b = YChartSegmentBarGtk(None, label)
    b.findDialog = lambda: _Dialog()
    b.setSegments(segments)
    b.setLegendPosition(legend)
    b.setMinimumSegmentWidth(min_width)
    if selected >= 0:
        b.setSelectedSegment(selected)
    b._create_backend_widget()
    # Root the area so it gets the theme's style (text color) when painted.
    win = Gtk.Window()
    win.set_child(b.get_backend_widget())
    WINDOWS.append(win)
    return b


def paint(b, cr):
    b.get_backend_widget().paint(cr, b, W, H)


def snapshot(b):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    paint(b, cairo.Context(surf))
    surf.flush()
    return surf


def px(surf, x, y):
    data, stride = surf.get_data(), surf.get_stride()
    o = int(y) * stride + int(x) * 4
    bb, g, r, a = data[o], data[o + 1], data[o + 2], data[o + 3]
    return r, g, bb, a


def near(rgba, hex_color, tol=40):
    want = tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return rgba[3] > 200 and sum(abs(a - b) for a, b in zip(rgba[:3], want)) <= tol


def centers(b):
    """Center (x, y) of each segment at the last paint."""
    area = b.get_backend_widget()
    bx, by, bw, bh = area._bar
    n = b.segmentCount()
    total = max(1.0, bw - (n - 1) * 2)
    return [(bx + (x0 + x1) / 2.0 + i * 2, by + bh / 2.0)
            for i, (x0, x1) in enumerate(b._segment_layout(total))]


def iterate(seconds=0.3):
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.01)


def main():
    if not Gtk.init_check():
        print("SKIP: no GDK display (see the docstring for a headless one)")
        return 0

    cases = [
        dict(),
        dict(legend=YChartLegendPosition.Bottom, selected=0),
        dict(min_width=120),
        dict(segments=[("only", 1, None, 0.5)], label=""),
        dict(segments=[]),
    ]
    sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H * len(cases))
    cr = cairo.Context(sheet)
    cr.set_source_rgb(0.94, 0.94, 0.94)
    cr.paint()
    bars = []
    for i, kw in enumerate(cases):
        b = make(**kw)
        bars.append(b)
        cr.save()
        cr.translate(0, H * i)
        paint(b, cr)
        cr.restore()
        cr.set_source_rgb(0.55, 0.55, 0.55)
        cr.rectangle(0, H * i, W, 1)
        cr.fill()
    if len(sys.argv) > 1:
        sheet.write_to_png(sys.argv[1])
    check("paint: all samples", True)

    # -- pixels --------------------------------------------------------------
    b = bars[0]
    surf = snapshot(b)
    area = b.get_backend_widget()
    check("layout: bar known", area._bar is not None and area._bar[2] > 100, area._bar)
    pts = centers(b)
    # free segment (no used area): probe under the label, inside the frame
    bx0, by0, bw0, bh0 = area._bar
    check("pixel: free tint", near(px(surf, pts[2][0], by0 + bh0 - 5), b._free_fill(2)),
          px(surf, pts[2][0], by0 + bh0 - 5))
    # fully used segment: its middle differs from the free tint
    check("pixel: used differs from free", not near(px(surf, *pts[1]), b._free_fill(1), 20),
          px(surf, *pts[1]))
    # frame: pixel at the first segment's top edge is the segment color
    bx, by, bw, bh = area._bar
    check("pixel: frame color", near(px(surf, pts[0][0], by + 1), "#3b6ea5"),
          px(surf, pts[0][0], by + 1))

    # minimum width respected on the painted layout
    b2 = bars[2]
    snapshot(b2)
    bx2, by2, bw2, bh2 = b2.get_backend_widget()._bar
    total = bw2 - 4
    widths = [x1 - x0 for x0, x1 in b2._segment_layout(total)]
    check("layout: minimum width", all(w >= min(120, total / 3) - 1e-6 for w in widths), widths)

    # -- input ---------------------------------------------------------------
    POSTED.clear()
    area._on_pressed(None, 1, *pts[1])
    check("click: segment posts Activated", len(POSTED) == 1 and POSTED[0].widget() is b
          and POSTED[0].reason() == YEventReason.Activated and b.selectedSegment() == 1)
    area._on_pressed(None, 1, 1, 1)
    check("click: outside bar ignored", len(POSTED) == 1)
    check("key: Right moves selection", area._on_key(None, Gdk.KEY_Right, 0, 0)
          and b.selectedSegment() == 2)
    check("key: Right stops at the end", area._on_key(None, Gdk.KEY_Right, 0, 0)
          and b.selectedSegment() == 2)
    check("key: Left moves selection", area._on_key(None, Gdk.KEY_Left, 0, 0)
          and b.selectedSegment() == 1)
    check("key: Enter activates", area._on_key(None, Gdk.KEY_Return, 0, 0) and len(POSTED) == 2)
    check("key: Space activates", area._on_key(None, Gdk.KEY_space, 0, 0) and len(POSTED) == 3)
    check("key: others not consumed", not area._on_key(None, Gdk.KEY_a, 0, 0))
    b.setNotify(False)
    area._on_pressed(None, 1, *pts[0])
    check("notify off: selects, no event", b.selectedSegment() == 0 and len(POSTED) == 3)
    b.setNotify(True)
    b.setEnabled(False)
    area._on_pressed(None, 1, *pts[1])
    check("disabled: no event", len(POSTED) == 3 and not area.is_sensitive())
    b.setEnabled(True)

    class _Tip:
        text = None

        def set_text(self, t):
            self.text = t
    tip = _Tip()
    b.setHelpText("help!")
    check("tooltip: segment text", area._on_query_tooltip(area, *pts[0], False, tip)
          and tip.text == "sda1\next4 1.8 TiB\nused 69%\nMounted on /mnt/d1", tip.text)
    check("tooltip: help text elsewhere", area._on_query_tooltip(area, 1, 1, False, tip)
          and tip.text == "help!")

    # -- real window: GTK calls the draw func --------------------------------
    b = make("Window")
    calls = []
    area = b.get_backend_widget()
    orig = area.paint
    area.paint = lambda *a: (calls.append(a[2:]), orig(*a))
    win = area.get_root()
    win.set_default_size(W, H)
    win.present()
    deadline = time.monotonic() + 3.0
    while not calls and time.monotonic() < deadline:
        iterate(0.1)
    check("window: draw func called", bool(calls), calls)
    check("window: natural size", area.get_content_width() > 200 and area.get_content_height() > 20,
          (area.get_content_width(), area.get_content_height()))
    n = len(calls)
    b.setSegmentUsedFraction(0, 0.2)
    # Broadway without a connected browser throttles the frame clock.
    deadline = time.monotonic() + 3.0
    while len(calls) <= n and time.monotonic() < deadline:
        iterate(0.1)
    check("window: redraw on change", len(calls) > n)
    win.destroy()
    iterate(0.1)

    print("FAILED: " + ", ".join(FAILURES) if FAILURES else "all passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
