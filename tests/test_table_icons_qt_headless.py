#!/usr/bin/env python3

"""Headless check of YTable cell icons on the Qt backend (QT_QPA_PLATFORM=offscreen).

The table model must answer DecorationRole with the QIcon of the cell icon
name, resolved through the common loader and cached per name.

Exit code 0 = pass.
"""

import os
import sys
import tempfile

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtWidgets, QtCore, QtGui  # noqa: E402

from _png import write_png  # noqa: E402
from manatools.aui.yui_common import YTableHeader, YTableItem  # noqa: E402
from manatools.aui.backends.qt import tableqt  # noqa: E402
from manatools.aui.backends.qt.tableqt import YTableQt  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
FAILURES = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def main():
    tmp = tempfile.mkdtemp(prefix="mana-table-icons-")
    png = os.path.join(tmp, "red.png")
    write_png(png)

    header = YTableHeader()
    header.addColumn("name")
    header.addColumn("info")
    header.addColumn("", checkBox=True)
    table = YTableQt(None, header)
    table.findDialog = lambda: None

    for label in ("Alice", "Bob"):
        item = YTableItem()
        item.addCell(label, png)
        item.addCell("plain")
        item.addCell(True)
        table.addItem(item)
    missing = YTableItem()
    missing.addCell("Eve", os.path.join(tmp, "nope", "missing.png"))
    missing.addCell("x")
    missing.addCell(False)
    table.addItem(missing)

    table._create_backend_widget()
    view = table.get_backend_widget()
    view.resize(400, 200)
    view.show()
    app.processEvents()

    model = table._model
    deco = QtCore.Qt.DecorationRole
    # the view sorts on show: look rows up by label
    rows = {model.data(model.index(r, 0), QtCore.Qt.DisplayRole): r for r in range(model.rowCount())}
    alice, bob, eve = rows["Alice"], rows["Bob"], rows["Eve"]

    calls = []
    real = tableqt._resolve_icon

    def counting(name):
        calls.append(name)
        return real(name)
    tableqt._resolve_icon = counting
    model._icon_cache.clear()
    try:
        ico = model.data(model.index(alice, 0), deco)
        check("file icon is a QIcon", isinstance(ico, QtGui.QIcon) and not ico.isNull(), ico)
        check("icon paints", ico is not None and not ico.pixmap(16, 16).isNull())
        ico2 = model.data(model.index(bob, 0), deco)
        check("same name served from cache", ico2 is ico and calls == [png], calls)
        check("plain cell has no icon", model.data(model.index(alice, 1), deco) is None)
        check("checkbox cell has no icon", model.data(model.index(alice, 2), deco) is None)
        n = len(calls)
        check("missing icon gives None", model.data(model.index(eve, 0), deco) is None)
        model.data(model.index(eve, 0), deco)
        check("miss is cached", len(calls) == n + 1, calls)
        check("label unchanged", model.data(model.index(alice, 0), QtCore.Qt.DisplayRole) == "Alice")
    finally:
        tableqt._resolve_icon = real

    # the view really paints the decoration
    img = view.grab().toImage()
    red = sum(1 for x in range(img.width()) for y in range(img.height())
              if QtGui.QColor(img.pixel(x, y)).getRgb()[:3] == (200, 30, 30))
    check("icon pixels painted", red >= 2 * 100, red)

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED: {FAILURES}")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
