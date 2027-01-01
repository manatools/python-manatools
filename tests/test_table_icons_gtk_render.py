#!/usr/bin/env python3

"""Rendering check of YTable cell icons on the GTK backend.

Needs a GDK display but no interaction; a headless one works:

    gtk4-broadwayd :5 &
    GDK_BACKEND=broadway BROADWAY_DISPLAY=:5 python3 tests/test_table_icons_gtk_render.py [out.png]

Shows a table in a real Gtk.Window, renders the window to a texture and looks
at the pixels: the solid red test icon must be painted at 16x16 inside its
cell, left of the label, in a begin-, a centre- and an end-aligned column, and
nowhere in a row without icons.  The optional PNG is for a visual check.

Exit code 0 = pass.
"""

import os
import sys
import tempfile
import time

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Gdk, Graphene  # noqa: E402

from _png import write_png  # noqa: E402
from manatools.aui.yui_common import YTableHeader, YTableItem, YAlignmentType  # noqa: E402
from manatools.aui.backends.gtk.tablegtk import YTableGtk  # noqa: E402

RED = (200, 30, 30)
FAILURES = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def iterate(seconds=0.5):
    ctx = GLib.MainContext.default()
    end = time.time() + seconds
    while time.time() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.01)


def cell_boxes(root):
    found, stack = [], [root]
    while stack:
        w = stack.pop()
        if getattr(w, "_img", None) is not None and getattr(w, "_lbl", None) is not None:
            found.append(w)
        c = w.get_first_child()
        while c is not None:
            stack.append(c)
            c = c.get_next_sibling()
    return found


def bounds(widget, win):
    ok, r = widget.compute_bounds(win)
    return (r.get_x(), r.get_y(), r.get_width(), r.get_height()) if ok else None


def render(win):
    """Return (width, height, stride, RGBA bytes, texture) of the window content."""
    w, h = win.get_width(), win.get_height()
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(win).snapshot(snap, w, h)
    node = snap.to_node()
    rect = Graphene.Rect().init(0, 0, w, h)
    tex = win.get_renderer().render_texture(node, rect)
    dl = Gdk.TextureDownloader.new(tex)
    dl.set_format(Gdk.MemoryFormat.R8G8B8A8)
    data, stride = dl.download_bytes()
    return tex.get_width(), tex.get_height(), stride, data.get_data(), tex


def red_bbox(pix, area, scale):
    """Bounding box (x, y, w, h, count) in widget units of the red pixels inside *area*."""
    width, height, stride, data = pix
    x0, y0, w, h = area
    xs, ys, n = [], [], 0
    for y in range(max(0, int(y0 * scale)), min(height, int((y0 + h) * scale) + 1)):
        base = y * stride
        for x in range(max(0, int(x0 * scale)), min(width, int((x0 + w) * scale) + 1)):
            o = base + 4 * x
            if (abs(data[o] - RED[0]) <= 12 and abs(data[o + 1] - RED[1]) <= 12
                    and abs(data[o + 2] - RED[2]) <= 12):
                xs.append(x)
                ys.append(y)
                n += 1
    if not n:
        return None
    return (min(xs) / scale, min(ys) / scale, (max(xs) - min(xs) + 1) / scale,
            (max(ys) - min(ys) + 1) / scale, n)


def main():
    if not Gtk.init_check():
        print("no GDK display: skipped")
        return 0
    out = sys.argv[1] if len(sys.argv) > 1 else None

    tmp = tempfile.mkdtemp(prefix="mana-table-icons-")
    png = os.path.join(tmp, "red.png")
    write_png(png, rgb=RED)

    header = YTableHeader()
    header.addColumn("begin")
    header.addColumn("centre", alignment=YAlignmentType.YAlignCenter)
    header.addColumn("end", alignment=YAlignmentType.YAlignEnd)
    table = YTableGtk(None, header)
    table.findDialog = lambda: None

    icons = YTableItem()
    for label in ("ibegin", "icentre", "iend"):
        icons.addCell(label, png)
    table.addItem(icons)
    plain = YTableItem()
    plain.addCells("pbegin", "pcentre", "pend")
    table.addItem(plain)

    table._create_backend_widget()
    win = Gtk.Window()
    win.set_default_size(520, 200)
    win.set_child(table.get_backend_widget())
    win.present()
    iterate()

    tw, th, stride, data, tex = render(win)
    scale = tw / max(1, win.get_width())
    pix = (tw, th, stride, data)
    check("window rendered", tw > 0 and th > 0 and len(data) >= stride * th, (tw, th, len(data)))
    if out:
        tex.save_to_png(out)
        print(f"rendering: {os.path.abspath(out)}")

    boxes = {b._lbl.get_text(): b for b in cell_boxes(win)}
    check("cells bound", len(boxes) == 6, sorted(boxes))

    for label in ("ibegin", "icentre", "iend"):
        box = boxes.get(label)
        if box is None:
            continue
        cell = bounds(box.get_parent(), win)
        lbl = bounds(box._lbl, win)
        hit = red_bbox(pix, cell, scale)
        if hit is None:
            check(f"{label}: icon painted", False, cell)
            continue
        x, y, w, h, n = hit
        check(f"{label}: icon painted", n >= 0.8 * 256 * scale * scale, hit)
        check(f"{label}: 16x16", abs(w - 16) <= 1 and abs(h - 16) <= 1, hit)
        check(f"{label}: left of the label", x + w <= lbl[0] + 0.5 and lbl[0] - (x + w) <= 8, (hit, lbl))
        check(f"{label}: vertically centred in the cell",
              abs((y + h / 2) - (cell[1] + cell[3] / 2)) <= 1.5, (hit, cell))
        check(f"{label}: inside the cell", x >= cell[0] and x + w <= cell[0] + cell[2], (hit, cell))

    # alignment: icon+label hug the start, the middle, the end of the cell
    def gaps(label):
        box = boxes[label]
        cell, b = bounds(box.get_parent(), win), bounds(box, win)
        return b[0] - cell[0], (cell[0] + cell[2]) - (b[0] + b[2])
    # The gap to the near edge is the box margin plus the theme's cell padding
    # (0 in Breeze, 6 in the default theme): compare with the text-only cell of
    # the same column instead of a fixed number of pixels.
    if all(k in boxes for k in ("ibegin", "icentre", "iend", "pbegin", "pend")):
        left, right = gaps("ibegin")
        plain = gaps("pbegin")[0]
        check("begin column: at the start", abs(left - plain) <= 1 and left < right,
              (left, right, plain))
        left, right = gaps("icentre")
        check("centre column: centred", abs(left - right) <= 1.5, (left, right))
        left, right = gaps("iend")
        plain = gaps("pend")[1]
        check("end column: at the end", abs(right - plain) <= 1 and right < left,
              (left, right, plain))

    for label in ("pbegin", "pcentre", "pend"):
        box = boxes.get(label)
        if box is None:
            continue
        check(f"{label}: no icon painted", red_bbox(pix, bounds(box.get_parent(), win), scale) is None)
        check(f"{label}: no room kept for an icon",
              abs(bounds(box._lbl, win)[0] - bounds(box, win)[0]) < 0.5)

    win.destroy()
    iterate(0.1)

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED: {FAILURES}")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
