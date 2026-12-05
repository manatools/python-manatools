#!/usr/bin/env python3

"""Automated check of YTable row activation on the GTK backend.

Needs a GDK display but no interaction; a headless one works:

    gtk4-broadwayd :5 &
    GDK_BACKEND=broadway BROADWAY_DISPLAY=:5 python3 tests/test_table_activated_gtk_headless.py

GTK 4 has no API to inject pointer or key events, so the double click and the
Enter key are not simulated. Both end in GtkColumnView::activate, and that is
what this drives: through the view's "list.activate-item" action (the one GTK
runs for Enter and for a double click on a row) and by emitting the signal.

Checked: Activated is posted once per activation and names the table; a row
that is not selected yet is selected first; notify(False) posts nothing; a
position outside the model is ignored; a multi-selection table posts
Activated and keeps its selection.

Exit code 0 = pass.
"""

import os
import sys
import time

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from manatools.aui.yui_common import YEventReason, YTableHeader, YTableItem  # noqa: E402
from manatools.aui.backends.gtk.tablegtk import YTableGtk  # noqa: E402

FAILURES = []
POSTED = []
WINDOWS = []


class _Dialog:
    def _post_event(self, ev):
        POSTED.append(ev)


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def iterate(seconds=0.2):
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.01)


def make(multi=False, checkbox=False):
    header = YTableHeader()
    header.addColumn("name")
    header.addColumn("info")
    if checkbox:
        header.addColumn("", checkBox=True)
    table = YTableGtk(None, header, multiSelection=multi)
    table.findDialog = lambda: _Dialog()
    items = []
    for i in range(4):
        item = YTableItem()
        item.addCell("row %d" % i)
        item.addCell("info %d" % i)
        if checkbox:
            item.addCell(False)
        table.addItem(item)
        items.append(item)
    table.setNotify(True)
    table._create_backend_widget()
    win = Gtk.Window()
    win.set_default_size(400, 300)
    win.set_child(table.get_backend_widget())
    win.present()
    WINDOWS.append(win)
    iterate()
    return table, items


def position_of(table, item):
    model = table._sort_model
    for pos in range(model.get_n_items()):
        if model.get_item(pos).item is item:
            return pos
    raise AssertionError("item not in the model")


def activate(table, pos, action=False):
    """Activate row *pos*; return the reasons posted."""
    del POSTED[:]
    view = table._column_view
    if action:
        # the action lives on the list widget inside the column view
        child, ok = view.get_first_child(), False
        while child is not None and not ok:
            ok = child.activate_action("list.activate-item", GLib.Variant("u", pos))
            child = child.get_next_sibling()
        if not ok:
            return None
    else:
        view.emit("activate", pos)
    iterate(0.1)
    return [ev.reason() for ev in POSTED]


def main():
    if not Gtk.init_check():
        print("SKIP: no GDK display (see the docstring for a headless one)")
        return 0
    ACT, SEL = YEventReason.Activated, YEventReason.SelectionChanged

    # -- activation of the selected row ---------------------------------------------
    table, items = make()
    table.selectItem(items[1], True)
    iterate(0.1)
    pos = position_of(table, items[1])
    got = activate(table, pos)
    check("activate selected row: one Activated only", got == [ACT], got)
    check("activate: event names the table", POSTED and POSTED[0].widget() is table)
    check("activate: selection kept", table.selectedItems() == [items[1]], table.selectedItems())

    got = activate(table, pos, action=True)
    check("list.activate-item action: reaches the handler", got == [ACT], got)

    # -- activation of a row that is not selected yet (Enter on the focused row) ----
    pos = position_of(table, items[3])
    got = activate(table, pos)
    check("activate unselected row: Activated posted", got is not None and got.count(ACT) == 1, got)
    check("activate unselected row: selected before the event",
          got is not None and got == [SEL, ACT], got)
    check("activate unselected row: selectedItem() is that row",
          table.selectedItems() == [items[3]], table.selectedItems())

    # -- position outside the model -----------------------------------------------
    got = activate(table, 99)
    check("out of range position: nothing posted", got == [], got)
    check("out of range position: selection kept", table.selectedItems() == [items[3]])

    # -- notify(False) ---------------------------------------------------------------
    table.setNotify(False)
    got = activate(table, position_of(table, items[3]))
    check("notify off, selected row: nothing posted", got == [], got)
    got = activate(table, position_of(table, items[0]))
    check("notify off, unselected row: nothing posted", got == [], got)
    check("notify off: row still selected", table.selectedItems() == [items[0]],
          table.selectedItems())
    table.setNotify(True)
    got = activate(table, position_of(table, items[0]))
    check("notify back on: Activated", got == [ACT], got)

    # -- table with a checkbox column -------------------------------------------------
    ctable, citems = make(checkbox=True)
    got = activate(ctable, position_of(ctable, citems[2]))
    check("checkbox table: row activation selects and posts Activated",
          got is not None and got.count(ACT) == 1 and ctable.selectedItems() == [citems[2]], got)
    check("checkbox table: no checkbox toggled",
          not any(bool(it.cell(2).checked()) for it in citems)
          and YEventReason.ValueChanged not in got, got)

    # -- multi-selection ----------------------------------------------------------------
    mtable, mitems = make(multi=True)
    mtable.selectItem(mitems[0], True)
    mtable.selectItem(mitems[2], True)
    iterate(0.1)
    before = list(mtable.selectedItems())
    got = activate(mtable, position_of(mtable, mitems[1]))
    check("multi: Activated posted", got == [ACT], got)
    check("multi: selection untouched", mtable.selectedItems() == before and len(before) == 2,
          mtable.selectedItems())

    for win in WINDOWS:
        win.destroy()
    iterate(0.1)
    print("FAILED: " + ", ".join(FAILURES) if FAILURES else "all passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
