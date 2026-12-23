#!/usr/bin/env python3

"""Regression tests for YTable column-width behavior across backends."""

import os
import subprocess
import sys

import pytest


_REPO_ROOT = os.path.dirname(os.path.dirname(__file__))


def _run_isolated(script: str):
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        cwd=_REPO_ROOT,
        env=dict(os.environ),
    )
    return proc.returncode, proc.stdout, proc.stderr


def test_qt_columns_fill_viewport_and_stay_resizable():
    script = r"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6 import QtWidgets, QtCore
except Exception:
    raise SystemExit(77)
from manatools.aui.yui_common import YTableHeader, YTableItem
from manatools.aui.backends.qt.tableqt import YTableQt

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
header = YTableHeader()
header.addColumn("Name")
header.addColumn("Description")
header.addColumn("Status")
table = YTableQt(None, header)
for i in range(6):
    item = YTableItem()
    item.addCell(f"Item {i}")
    item.addCell("Interactive package with a very long description to force elision")
    item.addCell("Installed")
    table.addItem(item)
if table.get_backend_widget() is None:
    table._create_backend_widget()
view = table.get_backend_widget()
view.resize(720, 240)
view.show()
for _ in range(6):
    app.processEvents()

model = table._model
viewport_width = view.viewport().width()
widths = [view.columnWidth(col) for col in range(model.columnCount())]
assert abs(sum(widths) - viewport_width) <= 1
last_col = model.columnCount() - 1
right_edge = view.horizontalHeader().sectionViewportPosition(last_col) + view.columnWidth(last_col)
assert abs(right_edge - viewport_width) <= 1
long_text = str(model.data(model.index(0, 1)))
assert view.textElideMode() == QtCore.Qt.TextElideMode.ElideRight
assert not view.wordWrap()
assert view.fontMetrics().horizontalAdvance(long_text) > view.columnWidth(1)
elided = view.fontMetrics().elidedText(long_text, QtCore.Qt.TextElideMode.ElideRight, view.columnWidth(1))
assert elided != long_text
before_resize = view.columnWidth(0)
view.horizontalHeader().resizeSection(0, before_resize + 40)
app.processEvents()
assert view.columnWidth(0) > before_resize + 10
view.resize(860, 240)
for _ in range(6):
    app.processEvents()
viewport_width = view.viewport().width()
widths = [view.columnWidth(col) for col in range(model.columnCount())]
assert abs(sum(widths) - viewport_width) <= 1
view.close()
view.deleteLater()
QtWidgets.QApplication.sendPostedEvents(None, 0)
app.processEvents()
"""
    code, out, err = _run_isolated(script)
    if code == 77:
        pytest.skip("Qt backend unavailable")
    assert code == 0, out + err


def test_gtk_column_expand_policy_unchanged():
    script = r"""
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gtk, Pango
from manatools.aui.yui_common import YTableHeader
from manatools.aui.backends.gtk.tablegtk import YTableGtk

if not Gtk.init_check():
    print("SKIP: no GDK display")
    raise SystemExit(77)

header = YTableHeader()
header.addColumn("Name")
header.addColumn("Description")
header.addColumn("", checkBox=True)
table = YTableGtk(None, header)
table._create_backend_widget()
columns = table._column_view.get_columns()
assert columns.get_n_items() == 3
col0 = columns.get_item(0)
col1 = columns.get_item(1)
col2 = columns.get_item(2)
assert col0.get_expand() and col1.get_expand()
assert not col2.get_expand()
assert col0.get_resizable() and col1.get_resizable() and col2.get_resizable()
list_item = Gtk.ListItem()
table._factory_setup(list_item, 1)
# the cell slot is a box holding icon + label (see _factory_setup)
label = list_item.get_child()._lbl
assert label.get_ellipsize() == Pango.EllipsizeMode.END
"""
    code, out, err = _run_isolated(script)
    if code == 77:
        pytest.skip("GTK backend unavailable: no GDK display")
    assert code == 0, out + err
