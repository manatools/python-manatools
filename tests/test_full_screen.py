"""Tests for AUI full-screen CLI setup and backend toggling."""

import curses
import importlib
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from manatools.args import AppArgs
from manatools.aui.yui import YUI
from manatools.aui.yui_common import YCancelEvent, YEventReason, YTimeoutEvent, YWidgetEvent


def test_full_screen_argument_sets_application_mode(monkeypatch):
    application = SimpleNamespace(calls=[])
    application.setFullScreen = application.calls.append
    monkeypatch.setattr(
        YUI, "application", classmethod(lambda cls: application)
    )
    monkeypatch.setattr(sys, "argv", ["example", "--full-screen"])

    parsed = AppArgs("example").args

    assert parsed.full_screen is True
    assert application.calls == [True]


def test_full_screen_argument_help_is_localizable(tmp_path):
    parser = AppArgs("example", localedir=str(tmp_path)).parser
    action = next(
        action for action in parser._actions
        if "--full-screen" in action.option_strings
    )

    assert action.help == "start in full-screen mode (toggle with F11)"


@pytest.mark.parametrize(
    ("module_name", "application_name", "window_attr", "fullscreen_method", "normal_method"),
    [
        ("manatools.aui.yui_gtk", "YApplicationGtk", "_window", "fullscreen", "unfullscreen"),
        ("manatools.aui.yui_qt", "YApplicationQt", "_qwidget", "showFullScreen", "showNormal"),
    ],
)
def test_desktop_backend_applies_full_screen_to_main_window(
    monkeypatch, module_name, application_name, window_attr,
    fullscreen_method, normal_method,
):
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        pytest.skip(f"{module_name} unavailable: {exc}")

    calls = []
    window = SimpleNamespace(
        **{
            fullscreen_method: lambda: calls.append(fullscreen_method),
            normal_method: lambda: calls.append(normal_method),
        }
    )
    dialog = SimpleNamespace(
        _dialog_type=module.YDialogType.YMainDialog,
        **{window_attr: window},
    )
    monkeypatch.setattr(
        module, "YDialogGtk" if "gtk" in module_name else "YDialogQt",
        SimpleNamespace(_open_dialogs=[dialog]),
    )
    application = getattr(module, application_name).__new__(
        getattr(module, application_name)
    )
    application._full_screen = False

    application.setFullScreen(True)
    assert application.fullScreen() is True
    application.toggleFullScreen()

    assert calls == [fullscreen_method, normal_method]
    assert application.fullScreen() is False


class _FakeWindow:
    def __init__(self, keys):
        self.keys = list(keys)

    def nodelay(self, _enabled):
        pass

    def getch(self):
        return self.keys.pop(0) if self.keys else -1


@pytest.mark.parametrize("key", [curses.KEY_F10, ord("\n")])
def test_curses_exit_keys_work(monkeypatch, key):
    from manatools.aui.backends.curses.dialogcurses import YDialogCurses
    from manatools.aui.backends.curses.pushbuttoncurses import YPushButtonCurses

    fake_ui = SimpleNamespace(_stdscr=SimpleNamespace())
    monkeypatch.setattr(YUI, "_instance", fake_ui)

    dialog = YDialogCurses()
    dialog._is_open = True
    dialog._backend_widget = _FakeWindow([key])
    dialog._draw_dialog = lambda: None
    button = YPushButtonCurses(dialog, "Close")
    button._focused = True
    dialog._focused_widget = button
    try:
        event = dialog.waitForEvent(100)
        if key == curses.KEY_F10:
            assert isinstance(event, YCancelEvent)
        else:
            assert isinstance(event, YWidgetEvent)
            assert event.widget() is button
            assert event.reason() == YEventReason.Activated
    finally:
        if dialog in YDialogCurses._open_dialogs:
            YDialogCurses._open_dialogs.remove(dialog)


@pytest.mark.parametrize(
    ("module_name", "class_name"),
    [
        ("manatools.aui.yui_curses", "YApplicationCurses"),
        ("manatools.aui.yui_web", "YApplicationWeb"),
    ],
)
def test_host_managed_backends_do_not_claim_full_screen(module_name, class_name):
    module = importlib.import_module(module_name)
    application = getattr(module, class_name)()

    application.setFullScreen(True)
    application.toggleFullScreen()

    assert application.fullScreen() is False


def test_curses_f11_is_not_intercepted(monkeypatch):
    from manatools.aui.backends.curses.dialogcurses import YDialogCurses
    from manatools.aui.yui_common import YWidget

    seen = []
    widget = YWidget()
    widget._handle_key = lambda key: seen.append(key) or False
    monkeypatch.setattr(YUI, "_instance", SimpleNamespace(_stdscr=SimpleNamespace()))
    dialog = YDialogCurses()
    dialog._is_open = True
    dialog._backend_widget = _FakeWindow([curses.KEY_F11])
    dialog._draw_dialog = lambda: None
    dialog._focused_widget = widget
    try:
        assert isinstance(dialog.waitForEvent(30), YTimeoutEvent)
        assert seen == [curses.KEY_F11]
    finally:
        YDialogCurses._open_dialogs.remove(dialog)


def test_qt_startup_f11_and_activation_preserve_full_screen(monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6 import QtCore, QtTest, QtWidgets
    from manatools.aui.yui_qt import YUIQt

    ui = YUIQt()
    monkeypatch.setattr(YUI, "_instance", ui)
    monkeypatch.setattr(sys, "argv", ["example", "--full-screen"])
    assert AppArgs("example").args.full_screen
    dialog = ui.widgetFactory().createMainDialog()
    try:
        dialog.open()
        QtWidgets.QApplication.processEvents()
        assert dialog._qwidget.isFullScreen()

        assert dialog.activate()
        QtWidgets.QApplication.processEvents()
        assert dialog._qwidget.isFullScreen()

        dialog._qwidget.showMinimized()
        QtWidgets.QApplication.processEvents()
        assert dialog._qwidget.isMinimized()
        assert dialog.activate()
        QtWidgets.QApplication.processEvents()
        assert dialog._qwidget.isFullScreen()

        QtTest.QTest.keyClick(dialog._qwidget, QtCore.Qt.Key.Key_F11)
        QtWidgets.QApplication.processEvents()
        assert not dialog._qwidget.isFullScreen()

        QtTest.QTest.keyClick(dialog._qwidget, QtCore.Qt.Key.Key_F11)
        QtWidgets.QApplication.processEvents()
        assert dialog._qwidget.isFullScreen()
    finally:
        dialog.destroy()
        ui.shutdown()


def test_gtk_full_screen_requested_before_window_is_presented(monkeypatch):
    pytest.importorskip("gi")
    from manatools.aui.backends.gtk.dialoggtk import YDialogGtk
    from manatools.aui.yui_common import YDialogType

    calls = []
    dialog = object.__new__(YDialogGtk)
    dialog._is_open = False
    dialog._dialog_type = YDialogType.YMainDialog
    dialog._window = SimpleNamespace(
        fullscreen=lambda: calls.append("fullscreen"),
        present=lambda: calls.append("present"),
    )
    monkeypatch.setattr(
        YUI, "application",
        classmethod(lambda cls: SimpleNamespace(fullScreen=lambda: True)),
    )

    dialog.open()

    assert calls == ["fullscreen", "present"]


def test_gtk_f11_toggles_full_screen(monkeypatch):
    pytest.importorskip("gi")
    from gi.repository import Gdk
    from manatools.aui.backends.gtk.dialoggtk import YDialogGtk

    calls = []
    monkeypatch.setattr(
        YUI, "application",
        classmethod(lambda cls: SimpleNamespace(toggleFullScreen=lambda: calls.append(True))),
    )
    dialog = object.__new__(YDialogGtk)

    assert dialog._on_default_key_captured(None, Gdk.KEY_F11, 0, 0)
    assert calls == [True]


@pytest.mark.skipif(sys.platform == "win32", reason="Requires a Unix pseudo-terminal")
@pytest.mark.parametrize("key", [b"\x1b[21~", b"\r"], ids=["f10", "close"])
def test_curses_example_exits_in_a_terminal(key):
    import pty
    import select

    master, slave = pty.openpty()
    env = os.environ.copy()
    env["TERM"] = "xterm"
    process = subprocess.Popen(
        [sys.executable, "-m", "examples.full_screen", "--ncurses", "--full-screen"],
        cwd=Path(__file__).resolve().parent.parent,
        env=env,
        stdin=slave, stdout=slave, stderr=slave,
    )
    os.close(slave)
    try:
        output = b""
        deadline = time.monotonic() + 5
        while b"Close" not in output and time.monotonic() < deadline:
            if select.select([master], [], [], 0.1)[0]:
                output += os.read(master, 8192)
        assert b"Close" in output, output
        os.write(master, key)
        assert process.wait(timeout=5) == 0
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
        os.close(master)
