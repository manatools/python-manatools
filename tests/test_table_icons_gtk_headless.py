#!/usr/bin/env python3

"""Automated check of YTable cell icons on the GTK backend.

Needs a GDK display but no interaction; a headless one works:

    gtk4-broadwayd :5 &
    GDK_BACKEND=broadway BROADWAY_DISPLAY=:5 python3 tests/test_table_icons_gtk_headless.py

Shows a table in a real Gtk.Window and inspects the bound cell widgets: a
cell with an icon name shows a Gtk.Image before its label, the others keep
it hidden, and a recycled slot drops the icon of its previous row.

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
from gi.repository import GLib, Gtk  # noqa: E402

from _png import write_png  # noqa: E402
from manatools.aui.yui_common import YTableHeader, YTableItem, YTableCell  # noqa: E402
from manatools.aui.backends.gtk import tablegtk  # noqa: E402
from manatools.aui.backends.gtk.tablegtk import YTableGtk  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def iterate(seconds=0.4):
    ctx = GLib.MainContext.default()
    end = time.time() + seconds
    while time.time() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.01)


def cell_boxes(root):
    """Return every icon+label cell box below *root*."""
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


def main():
    if not Gtk.init_check():
        print("no GDK display: skipped")
        return 0

    tmp = tempfile.mkdtemp(prefix="mana-table-icons-")
    png = os.path.join(tmp, "red.png")
    write_png(png)

    header = YTableHeader()
    header.addColumn("name")
    header.addColumn("info")
    header.addColumn("", checkBox=True)
    table = YTableGtk(None, header)
    table.findDialog = lambda: None

    for label in ("Alice", "Bob"):
        item = YTableItem()
        item.addCell(label, png)
        item.addCell("plain")
        item.addCell(True)
        table.addItem(item)

    calls = []
    real = tablegtk._resolve_icon

    def counting(name, size=16):
        calls.append(name)
        return real(name, size=size)
    tablegtk._resolve_icon = counting
    try:
        table._create_backend_widget()
        win = Gtk.Window()
        win.set_default_size(420, 220)
        win.set_child(table.get_backend_widget())
        win.present()
        iterate()

        boxes = {b._lbl.get_text(): b for b in cell_boxes(win)}
        check("cells bound", {"Alice", "Bob", "plain"} <= set(boxes), sorted(boxes))
        alice = boxes.get("Alice")
        if alice is not None:
            img = alice._img
            check("icon shown", img.get_visible() and img.get_storage_type() != Gtk.ImageType.EMPTY,
                  img.get_storage_type())
            check("icon precedes label", alice.get_first_child() is img and img.get_next_sibling() is alice._lbl)
            check("icon size", img.get_pixel_size() == 16, img.get_pixel_size())
        plain = boxes.get("plain")
        if plain is not None:
            check("plain cell icon hidden", not plain._img.get_visible())
        check("resolved once per name", calls == [png], calls)

        # a recycled slot must drop the icon of the row it showed before
        if alice is not None:
            table._bind_cell_image(alice._img, YTableCell("no icon"))
            check("rebind without icon hides it",
                  not alice._img.get_visible() and alice._img.get_storage_type() == Gtk.ImageType.EMPTY)
            table._bind_cell_image(alice._img, YTableCell("theme", "folder"))
            check("rebind with theme icon shows it", alice._img.get_visible())
            table._bind_cell_image(alice._img, None)
            check("rebind without cell hides it", not alice._img.get_visible())

        win.destroy()
        iterate(0.1)
    finally:
        tablegtk._resolve_icon = real

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED: {FAILURES}")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
