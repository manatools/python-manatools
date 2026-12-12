#!/usr/bin/env python3

"""Unit tests for YDialog.setSize() behavior across backends."""

import importlib
import os
import time

import pytest


def _load_backend(module_name, factory_name, dialog_name, skip_reason, dialog_module_name=None):
    if module_name.endswith("yui_qt"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        pytest.skip(f"{skip_reason}: {exc}")
    if dialog_module_name:
        try:
            dialog_module = importlib.import_module(dialog_module_name)
        except Exception as exc:
            pytest.skip(f"{skip_reason}: {exc}")
        return getattr(module, factory_name), getattr(dialog_module, dialog_name)
    return getattr(module, factory_name), getattr(module, dialog_name)


def _qt_pump_events():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance()
    if app is not None:
        app.processEvents()


def _qt_ensure_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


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


@pytest.mark.parametrize(
    "backend,module_name,factory_name,dialog_name,skip_reason,dialog_module_name",
    [
        ("qt", "manatools.aui.yui_qt", "YWidgetFactoryQt", "YDialogQt", "Qt backend unavailable", None),
        ("curses", "manatools.aui.yui_curses", "YWidgetFactoryCurses", "YDialogCurses", "ncurses backend unavailable", None),
        ("web", "manatools.aui.yui_web", "YWidgetFactoryWeb", "YDialogWeb", "Web backend unavailable", "manatools.aui.backends.web.dialogweb"),
    ],
)
def test_set_size_exists_and_callable_all_backends(
    backend, module_name, factory_name, dialog_name, skip_reason, dialog_module_name
):
    _factory_cls, dialog_cls = _load_backend(
        module_name, factory_name, dialog_name, skip_reason, dialog_module_name=dialog_module_name
    )
    dialog = dialog_cls()
    try:
        assert hasattr(dialog, "setSize"), f"{backend} dialog has no setSize()"
        dialog.setSize(320, 240)
    finally:
        if backend == "curses":
            open_dialogs = getattr(dialog_cls, "_open_dialogs", [])
            if dialog in open_dialogs:
                open_dialogs.remove(dialog)
        else:
            try:
                dialog.destroy(doThrow=False)
            except Exception:
                pass


def _exercise_qt_set_size():
    _qt_ensure_app()
    factory_cls, dialog_cls = _load_backend(
        "manatools.aui.yui_qt",
        "YWidgetFactoryQt",
        "YDialogQt",
        "Qt backend unavailable",
    )
    factory = factory_cls()

    dlg_pre = dialog_cls()
    try:
        factory.createMinSize(dlg_pre, 420, 320)
        dlg_pre.setSize(100, 120)
        dlg_pre.open()
        _qt_pump_events()
        assert dlg_pre.width() >= 420
        assert dlg_pre.height() >= 320
    finally:
        try:
            dlg_pre.destroy(doThrow=False)
        except Exception:
            pass

    dlg_post = dialog_cls()
    try:
        dlg_post.open()
        _qt_pump_events()
        base_w = dlg_post.width()
        base_h = dlg_post.height()
        dlg_post.setSize(base_w + 80, base_h + 60)
        _qt_pump_events()
        assert dlg_post.width() >= base_w + 80
        assert dlg_post.height() >= base_h + 60
    finally:
        try:
            dlg_post.destroy(doThrow=False)
        except Exception:
            pass

    dlg_invalid = dialog_cls()
    try:
        dlg_invalid.open()
        _qt_pump_events()
        w0 = dlg_invalid.width()
        h0 = dlg_invalid.height()
        for invalid in [(0, 100), (-1, 100), (100, 0), (None, 200), ("100", 200), (100, "200"), (100.5, 200), (True, 200), (200, 200000)]:
            dlg_invalid.setSize(invalid[0], invalid[1])
        _qt_pump_events()
        assert dlg_invalid.width() == w0
        assert dlg_invalid.height() == h0
    finally:
        try:
            dlg_invalid.destroy(doThrow=False)
        except Exception:
            pass

    dlg_default = dialog_cls()
    dlg_invalid_before_open = dialog_cls()
    try:
        dlg_default.open()
        dlg_invalid_before_open.setSize(0, 0)
        dlg_invalid_before_open.open()
        _qt_pump_events()
        assert dlg_default.width() == dlg_invalid_before_open.width()
        assert dlg_default.height() == dlg_invalid_before_open.height()
    finally:
        for dialog in (dlg_default, dlg_invalid_before_open):
            try:
                dialog.destroy(doThrow=False)
            except Exception:
                pass


def _exercise_gtk_set_size():
    _gtk_ensure_display()
    factory_cls, dialog_cls = _load_backend(
        "manatools.aui.yui_gtk",
        "YWidgetFactoryGtk",
        "YDialogGtk",
        "GTK backend unavailable",
    )
    factory = factory_cls()

    dlg_pre = dialog_cls()
    try:
        factory.createMinSize(dlg_pre, 420, 320)
        dlg_pre.setSize(100, 120)
        dlg_pre.open()
        _gtk_pump_events()
        assert dlg_pre.width() >= 420
        assert dlg_pre.height() >= 320
    finally:
        try:
            dlg_pre.destroy(doThrow=False)
        except Exception:
            pass

    dlg_post = dialog_cls()
    try:
        dlg_post.open()
        _gtk_pump_events()
        base_w = dlg_post.width()
        base_h = dlg_post.height()
        dlg_post.setSize(base_w + 80, base_h + 60)
        _gtk_pump_events()
        assert dlg_post.width() >= base_w + 80
        assert dlg_post.height() >= base_h + 60
    finally:
        try:
            dlg_post.destroy(doThrow=False)
        except Exception:
            pass

    dlg_invalid = dialog_cls()
    try:
        dlg_invalid.open()
        _gtk_pump_events()
        w0 = dlg_invalid.width()
        h0 = dlg_invalid.height()
        for invalid in [(0, 100), (-1, 100), (100, 0), (None, 200), ("100", 200), (100, "200"), (100.5, 200), (True, 200), (200, 200000)]:
            dlg_invalid.setSize(invalid[0], invalid[1])
        _gtk_pump_events()
        assert dlg_invalid.width() == w0
        assert dlg_invalid.height() == h0
    finally:
        try:
            dlg_invalid.destroy(doThrow=False)
        except Exception:
            pass

    dlg_default = dialog_cls()
    dlg_invalid_before_open = dialog_cls()
    try:
        dlg_default.open()
        dlg_invalid_before_open.setSize(0, 0)
        dlg_invalid_before_open.open()
        _gtk_pump_events()
        assert dlg_default.width() == dlg_invalid_before_open.width()
        assert dlg_default.height() == dlg_invalid_before_open.height()
    finally:
        for dialog in (dlg_default, dlg_invalid_before_open):
            try:
                dialog.destroy(doThrow=False)
            except Exception:
                pass


def test_set_size_qt_behaviour():
    _exercise_qt_set_size()


def test_set_size_gtk_behaviour():
    _exercise_gtk_set_size()


@pytest.mark.parametrize(
    "backend,module_name,factory_name,dialog_name,skip_reason,dialog_module_name",
    [
        ("curses", "manatools.aui.yui_curses", "YWidgetFactoryCurses", "YDialogCurses", "ncurses backend unavailable", None),
        ("web", "manatools.aui.yui_web", "YWidgetFactoryWeb", "YDialogWeb", "Web backend unavailable", "manatools.aui.backends.web.dialogweb"),
    ],
)
def test_set_size_noop_backends_do_not_raise(
    backend, module_name, factory_name, dialog_name, skip_reason, dialog_module_name
):
    _factory_cls, dialog_cls = _load_backend(
        module_name, factory_name, dialog_name, skip_reason, dialog_module_name=dialog_module_name
    )
    dialog = dialog_cls()
    try:
        before = (dialog.width(), dialog.height())
        dialog.setSize(640, 480)
        dialog.setSize(None, 1)
        after = (dialog.width(), dialog.height())
        assert before == after
    finally:
        if backend == "curses":
            open_dialogs = getattr(dialog_cls, "_open_dialogs", [])
            if dialog in open_dialogs:
                open_dialogs.remove(dialog)
        else:
            try:
                dialog.destroy(doThrow=False)
            except Exception:
                pass
