#!/usr/bin/env python3

"""Headless check of YTable row activation on the Qt backend (QT_QPA_PLATFORM=offscreen).

Sends real mouse and key events to the QTableView:
- a double click on a row posts one Activated YWidgetEvent for that row;
- Return and Enter on the current, selected row post Activated, also when the
  current cell is a checkbox; with no selected row they post nothing;
- a double click on a checkbox cell toggles it and does not activate;
- a single click only selects;
- notify(False) posts nothing.

Exit code 0 = pass.
"""

import os
import sys

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtWidgets, QtCore, QtGui  # noqa: E402

from manatools.aui.yui_common import YEventReason, YTableHeader, YTableItem  # noqa: E402
from manatools.aui.backends.qt.tableqt import YTableQt  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
FAILURES = []
POSTED = []
Ev = QtCore.QEvent.Type
LEFT = QtCore.Qt.MouseButton.LeftButton
NOBTN = QtCore.Qt.MouseButton.NoButton
NOMOD = QtCore.Qt.KeyboardModifier.NoModifier
CHECK_COL = 2


class _Dialog:
    def _post_event(self, ev):
        POSTED.append(ev)


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def reasons():
    return [ev.reason() for ev in POSTED]


def mouse(view, kind, pos, buttons):
    vp = view.viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           LEFT, buttons, NOMOD)
    QtWidgets.QApplication.sendEvent(vp, ev)


def click(view, index):
    pos = view.visualRect(index).center()
    mouse(view, Ev.MouseButtonPress, pos, LEFT)
    mouse(view, Ev.MouseButtonRelease, pos, NOBTN)
    app.processEvents()


def double_click(view, index):
    """The event sequence of a real double click: press, release, dblclick, release."""
    pos = view.visualRect(index).center()
    mouse(view, Ev.MouseButtonPress, pos, LEFT)
    mouse(view, Ev.MouseButtonRelease, pos, NOBTN)
    mouse(view, Ev.MouseButtonDblClick, pos, LEFT)
    mouse(view, Ev.MouseButtonRelease, pos, NOBTN)
    app.processEvents()


def key(view, k):
    for kind in (Ev.KeyPress, Ev.KeyRelease):
        QtWidgets.QApplication.sendEvent(view, QtGui.QKeyEvent(kind, k, NOMOD))
    app.processEvents()


def main():
    ACT = YEventReason.Activated
    header = YTableHeader()
    header.addColumn("name")
    header.addColumn("info")
    header.addColumn("", checkBox=True)
    table = YTableQt(None, header)
    table.findDialog = lambda: _Dialog()

    items = {}
    for label in ("Alice", "Bob", "Eve"):
        item = YTableItem()
        item.addCell(label)
        item.addCell("plain")
        item.addCell(False)
        table.addItem(item)
        items[label] = item
    table.setNotify(True)

    table._create_backend_widget()
    view = table.get_backend_widget()
    view.resize(400, 200)
    view.show()
    app.processEvents()

    model = table._model
    # the view sorts on show: look rows up by label
    rows = {model.data(model.index(r, 0), QtCore.Qt.DisplayRole): r for r in range(model.rowCount())}

    def cell(label, col=0):
        return model.index(rows[label], col)

    # -- double click -------------------------------------------------------------
    del POSTED[:]
    double_click(view, cell("Bob"))
    check("double click: one Activated", reasons().count(ACT) == 1, reasons())
    check("double click: event names the table",
          all(ev.widget() is table for ev in POSTED), POSTED)
    check("double click: row is the selected one", table.selectedItem() is items["Bob"],
          table.selectedItem())

    del POSTED[:]
    double_click(view, cell("Eve", 1))
    check("double click on another column: Activated, row selected",
          reasons().count(ACT) == 1 and table.selectedItem() is items["Eve"], reasons())

    # -- single click only selects ---------------------------------------------------
    del POSTED[:]
    click(view, cell("Alice"))
    check("single click: selects, no Activated", ACT not in reasons()
          and table.selectedItem() is items["Alice"], reasons())

    # -- Return / Enter on the current row ----------------------------------------
    for name, k in (("Return", QtCore.Qt.Key.Key_Return), ("Enter", QtCore.Qt.Key.Key_Enter)):
        del POSTED[:]
        key(view, k)
        check(f"{name}: one Activated", reasons() == [ACT], reasons())
        check(f"{name}: selection kept", table.selectedItem() is items["Alice"])

    del POSTED[:]
    view.setCurrentIndex(cell("Alice", CHECK_COL))
    app.processEvents()
    del POSTED[:]
    key(view, QtCore.Qt.Key.Key_Return)
    check("Return with a checkbox cell current: still activates the row",
          reasons() == [ACT], reasons())

    del POSTED[:]
    key(view, QtCore.Qt.Key.Key_Space)
    key(view, QtCore.Qt.Key.Key_Down)
    check("other keys do not activate", ACT not in reasons(), reasons())

    view.clearSelection()
    app.processEvents()
    del POSTED[:]
    key(view, QtCore.Qt.Key.Key_Return)
    check("Return with no selected row: nothing", ACT not in reasons(), reasons())

    # -- double click on a checkbox cell ----------------------------------------
    del POSTED[:]
    double_click(view, cell("Bob", CHECK_COL))
    check("checkbox double click: no Activated", ACT not in reasons(), reasons())
    check("checkbox double click: still reaches the checkbox",
          YEventReason.ValueChanged in reasons(), reasons())

    # -- notify(False) ----------------------------------------------------------------
    table.setNotify(False)
    del POSTED[:]
    double_click(view, cell("Eve"))
    check("notify off: double click posts nothing", POSTED == [], reasons())
    check("notify off: row still selected", table.selectedItem() is items["Eve"])
    key(view, QtCore.Qt.Key.Key_Return)
    check("notify off: Return posts nothing", POSTED == [], reasons())
    table.setNotify(True)
    del POSTED[:]
    key(view, QtCore.Qt.Key.Key_Return)
    check("notify back on: Return activates", reasons() == [ACT], reasons())

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED: {FAILURES}")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
