#!/usr/bin/env python3

"""Regression tests for YTable column width distribution across backends."""

import os
import time

import pytest

from manatools.aui.yui_common import YTableHeader, YTableItem


def _qt_ensure_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        from PySide6 import QtWidgets
    except Exception as exc:
        pytest.skip(f"Qt backend unavailable: {exc}")
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _qt_pump_events(app, rounds=3):
    for _ in range(rounds):
        app.processEvents()


def _gtk_ensure_display():
    try:
        import gi
    except Exception as exc:
        pytest.skip(f"GTK backend unavailable: {exc}")
    try:
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk
    except Exception as exc:
        pytest.skip(f"GTK backend unavailable: {exc}")
    if not Gtk.init_check():
        pytest.skip("GTK backend unavailable: no GDK display")
    return Gtk


def _gtk_pump_events(seconds=0.1):
    import gi
    gi.require_version("GLib", "2.0")
    from gi.repository import GLib

    deadline = time.monotonic() + seconds
    ctx = GLib.MainContext.default()
    while time.monotonic() < deadline:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.01)


def _make_qt_table():
    from manatools.aui.backends.qt.tableqt import YTableQt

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
    return table, table.get_backend_widget()


def test_qt_columns_fill_viewport_and_stay_resizable():
    from PySide6 import QtCore

    app = _qt_ensure_app()
    table, view = _make_qt_table()
    view.resize(720, 240)
    view.show()
    _qt_pump_events(app, rounds=6)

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
    elided = view.fontMetrics().elidedText(
        long_text, QtCore.Qt.TextElideMode.ElideRight, view.columnWidth(1)
    )
    assert elided != long_text

    before_resize = view.columnWidth(0)
    view.horizontalHeader().resizeSection(0, before_resize + 40)
    _qt_pump_events(app)
    assert view.columnWidth(0) > before_resize + 10

    view.resize(860, 240)
    _qt_pump_events(app, rounds=6)
    viewport_width = view.viewport().width()
    widths = [view.columnWidth(col) for col in range(model.columnCount())]
    assert abs(sum(widths) - viewport_width) <= 1
    view.deleteLater()


def test_gtk_column_expand_policy_unchanged():
    Gtk = _gtk_ensure_display()
    import gi
    gi.require_version("Pango", "1.0")
    from gi.repository import Pango

    from manatools.aui.backends.gtk.tablegtk import YTableGtk

    header = YTableHeader()
    header.addColumn("Name")
    header.addColumn("Description")
    header.addColumn("", checkBox=True)
    table = YTableGtk(None, header)
    table._create_backend_widget()
    win = Gtk.Window()
    win.set_default_size(420, 220)
    win.set_child(table.get_backend_widget())
    win.present()
    _gtk_pump_events()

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
    label = list_item.get_child()
    assert label.get_ellipsize() == Pango.EllipsizeMode.END

    win.destroy()
    _gtk_pump_events()
